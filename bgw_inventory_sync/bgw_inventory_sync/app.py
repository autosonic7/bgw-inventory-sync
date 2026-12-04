import io
import pandas as pd
import streamlit as st

st.set_page_config(page_title="BGW Inventory Sync", page_icon="📦", layout="wide")
st.title("BGW Inventory Sync")
st.caption("Compare your warehouse inventory with a Shopify inventory export and create an updated Shopify CSV.")

with st.sidebar:
    st.header("Upload files")
    inventory_file = st.file_uploader("Warehouse inventory (.xlsx or .csv)", type=["xlsx", "xls", "csv"], key="inv")
    shopify_file = st.file_uploader("Shopify inventory export (.csv)", type=["csv"], key="shop")
    st.divider()
    st.info("Safety-first: duplicate Shopify SKUs are flagged and skipped by default. Only uniquely matched Shopify SKUs are updated.")


def read_inventory(file):
    if file.name.lower().endswith('.csv'):
        return pd.read_csv(file, dtype=str)
    xls = pd.ExcelFile(file)
    sheet = 'INVENTORY' if 'INVENTORY' in xls.sheet_names else xls.sheet_names[0]
    return pd.read_excel(file, sheet_name=sheet, dtype=str)


def norm(v):
    if pd.isna(v):
        return ""
    return str(v).strip().upper()

if inventory_file and shopify_file:
    try:
        inventory_file.seek(0)
        inv = read_inventory(inventory_file)
        shopify_file.seek(0)
        shop = pd.read_csv(shopify_file, dtype=str, keep_default_na=False)
    except Exception as e:
        st.error(f"Could not read one of the files: {e}")
        st.stop()

    st.subheader("1. Map the columns")
    c1, c2, c3 = st.columns(3)
    inv_cols = list(inv.columns)
    shop_cols = list(shop.columns)
    with c1:
        inv_sku_col = st.selectbox("Warehouse SKU column", inv_cols, index=inv_cols.index('SKU') if 'SKU' in inv_cols else 0)
    with c2:
        qty_candidates = [c for c in inv_cols if str(c).strip().lower() in ['on hand', 'quantity', 'qty', 'stock', 'available']]
        inv_qty_col = st.selectbox("Warehouse quantity column", inv_cols, index=inv_cols.index(qty_candidates[0]) if qty_candidates else 0)
    with c3:
        shop_sku_col = st.selectbox("Shopify SKU column", shop_cols, index=shop_cols.index('SKU') if 'SKU' in shop_cols else 0)

    qty_target_candidates = [c for c in shop_cols if c.strip().lower() == 'on hand (new)']
    target_default = qty_target_candidates[0] if qty_target_candidates else shop_cols[-1]
    target_col = st.selectbox("Shopify quantity-to-update column", shop_cols, index=shop_cols.index(target_default))

    inv['_sku_norm'] = inv[inv_sku_col].map(norm)
    inv['_qty_num'] = pd.to_numeric(inv[inv_qty_col], errors='coerce')
    inv_valid = inv[inv['_sku_norm'].ne('')].copy()
    inv_dups = inv_valid[inv_valid['_sku_norm'].duplicated(keep=False)]
    inv_unique = inv_valid[~inv_valid['_sku_norm'].duplicated(keep=False)].copy()
    source_map = dict(zip(inv_unique['_sku_norm'], inv_unique['_qty_num']))

    shop['_sku_norm'] = shop[shop_sku_col].map(norm)
    shop_valid = shop[shop['_sku_norm'].ne('')]
    duplicate_skus = set(shop_valid.loc[shop_valid['_sku_norm'].duplicated(keep=False), '_sku_norm'])
    shop_counts = shop_valid['_sku_norm'].value_counts()

    matched_unique = set(source_map).intersection(set(shop_valid['_sku_norm']))
    unique_shop_matches = {s for s in matched_unique if shop_counts.get(s, 0) == 1}
    duplicate_matched = matched_unique.intersection(duplicate_skus)
    source_unmatched = set(source_map) - set(shop_valid['_sku_norm'])
    shop_unmatched = set(shop_valid['_sku_norm']) - set(source_map)

    st.subheader("2. Match summary")
    m1,m2,m3,m4,m5 = st.columns(5)
    m1.metric("Warehouse unique SKUs", len(source_map))
    m2.metric("Unique Shopify matches", len(unique_shop_matches))
    m3.metric("Matched duplicate Shopify SKUs", len(duplicate_matched))
    m4.metric("Warehouse SKUs not found", len(source_unmatched))
    m5.metric("Duplicate warehouse SKUs", len(set(inv_dups['_sku_norm'])))

    if len(inv_dups):
        st.warning("Some warehouse SKUs are duplicated. These are excluded from automatic updates until corrected.")
        st.dataframe(inv_dups[[inv_sku_col, inv_qty_col]], use_container_width=True)

    st.subheader("3. Preview proposed changes")
    update_duplicates = st.checkbox("Also update every Shopify row for SKUs duplicated in Shopify (use only if these listings share one stock pool)", value=False)
    allowed = unique_shop_matches | (duplicate_matched if update_duplicates else set())
    out = shop.copy()
    proposed = []
    for i, row in out.iterrows():
        sku = row['_sku_norm']
        if sku in allowed and sku in source_map and pd.notna(source_map[sku]):
            old = row.get(target_col, '')
            new = int(source_map[sku]) if float(source_map[sku]).is_integer() else float(source_map[sku])
            out.at[i, target_col] = str(new)
            proposed.append({'CSV row': i + 2, 'SKU': row[shop_sku_col], 'Title': row.get('Title',''), 'Current target value': old, 'New warehouse quantity': new, 'Action': 'UPDATE'})
    preview = pd.DataFrame(proposed)
    if preview.empty:
        st.info("No safe SKU matches are currently eligible for updates. Check column mappings and SKU spelling.")
    else:
        st.dataframe(preview, use_container_width=True, hide_index=True)
        st.caption(f"Rows proposed for update: {len(preview)}. Original file is not modified.")

    if duplicate_matched:
        dup_report = shop[shop['_sku_norm'].isin(duplicate_matched)][[c for c in ['Title', shop_sku_col, 'Available (not editable)', 'On hand (current)', target_col] if c in shop.columns]].copy()
        st.subheader("Repeated Shopify SKU review")
        st.caption("These matching SKUs occur on multiple Shopify rows. They are skipped unless you opt in above.")
        st.dataframe(dup_report, use_container_width=True, hide_index=True)

    st.subheader("4. Download")
    out = out.drop(columns=['_sku_norm'], errors='ignore')
    csv_bytes = out.to_csv(index=False).encode('utf-8-sig')
    st.download_button("Download updated Shopify CSV", data=csv_bytes, file_name="Shopify_inventory_updated.csv", mime="text/csv", disabled=preview.empty)
    if source_unmatched:
        unmatched_df = pd.DataFrame({'Warehouse SKU not found in Shopify': sorted(source_unmatched)})
        st.download_button("Download unmatched warehouse SKUs", data=unmatched_df.to_csv(index=False).encode('utf-8-sig'), file_name="unmatched_warehouse_skus.csv", mime="text/csv")
else:
    st.markdown("### How to use")
    st.markdown("1. Upload your warehouse inventory workbook.\n2. Upload your active Shopify inventory CSV export.\n3. Confirm the SKU and quantity columns.\n4. Review proposed updates and duplicate warnings.\n5. Download the generated Shopify CSV.")
    st.warning("This tool creates a file for review. It does not connect to Shopify or change your online inventory directly.")
