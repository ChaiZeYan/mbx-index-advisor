# Olist dataset

The nine CSV files of the **Brazilian E-Commerce Public Dataset by Olist**, used in the experiments.

- **Author:** Olist
- **Source:** https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
- **Licence:** [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). This licence applies to
  everything in this folder except `unpack.py`: credit Olist, use it for non-commercial purposes only, and share it under the same licence.
- **Changes:** none to the data. The files were only compressed, and the geolocation file was split into two parts
  to keep each upload small.

The data was anonymised by Olist before it was published.

## Unpack

```powershell
python dataset/unpack.py
```

This writes the nine original CSV files to `data/olist/`, where the code looks for them, and checks each one
against `SHA256SUMS.txt`.

| File | Rows |
|---|---|
| `olist_orders_dataset.csv` | 99,441 |
| `olist_customers_dataset.csv` | 99,441 |
| `olist_order_items_dataset.csv` | 112,650 |
| `olist_order_payments_dataset.csv` | 103,886 |
| `olist_order_reviews_dataset.csv` | 99,224 |
| `olist_products_dataset.csv` | 32,951 |
| `olist_sellers_dataset.csv` | 3,095 |
| `olist_geolocation_dataset.csv` | 1,000,163 |
| `product_category_name_translation.csv` | 71 |
