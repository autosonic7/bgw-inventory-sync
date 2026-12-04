# BGW Inventory Sync (prototype)

A Streamlit web app that compares warehouse inventory (Excel/CSV) against a Shopify inventory CSV export and generates a revised CSV for review/import.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy on Streamlit Community Cloud

1. Create a GitHub repository and upload `app.py`, `requirements.txt`, and `README.md`.
2. In Streamlit Community Cloud, create an app from that repository.
3. Select `app.py` as the entry point.
4. Deploy.

## Safety behavior

- Uses normalized exact SKU matching (trim whitespace, uppercase).
- Duplicate warehouse SKUs are excluded from the automatic map.
- Shopify SKUs duplicated across rows are skipped by default; optional checkbox allows applying the same stock value to every matching row. Use that only if the listings truly share one inventory pool.
- Does not edit the original uploaded files or connect to Shopify's API.
- Review the generated CSV before importing it into Shopify.
