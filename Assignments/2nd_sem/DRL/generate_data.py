"""
generate_data.py
Generates representative datasets matching the exact schema and characteristics of the official BITS datasets:
1. credit_card_fraud.csv: amt, category, is_fraud (and common extra columns like cc_num, trans_date_trans_time, merchant, first, last, gender, street, city, state, zip, lat, long, city_pop, job, dob, trans_num, unix_time, merch_lat, merch_long)
2. inventory_sales.csv: Product, Quantity Ordered, Cost per Unit, Order Date, Month, etc.
Also supports directly using real CSV files if placed in the folder.
"""
import os
import numpy as np
import pandas as pd

def generate_fraud_dataset(filepath="credit_card_fraud.csv", n_records=50000, seed=57):
    if os.path.exists(filepath):
        print(f"Dataset {filepath} already exists. Using existing file.")
        return
    
    np.random.seed(seed)
    categories = [
        "grocery_pos", "entertainment", "gas_transport", "misc_net",
        "shopping_net", "shopping_pos", "food_dining", "personal_care",
        "health_fitness", "travel", "kids_pets", "home"
    ]
    
    # Generate realistic transaction amounts (lognormal)
    amt = np.round(np.random.lognormal(mean=3.5, sigma=1.2, size=n_records), 2)
    amt = np.clip(amt, 1.0, 5000.0)
    
    chosen_cats = np.random.choice(categories, size=n_records)
    
    # Fraud probabilities vary by category and high transaction amounts
    base_prob = 0.005 # 0.5% base fraud
    fraud_probs = np.zeros(n_records)
    for i in range(n_records):
        p = base_prob
        if chosen_cats[i] in ["shopping_net", "misc_net", "travel"]:
            p += 0.03
        if amt[i] > 300:
            p += 0.08
        if amt[i] > 1000 and chosen_cats[i] in ["shopping_net", "misc_net"]:
            p += 0.20
        fraud_probs[i] = min(p, 0.45)
    
    is_fraud = (np.random.rand(n_records) < fraud_probs).astype(int)
    
    # Include standard Kaggle / BITS fraud dataset columns
    df = pd.DataFrame({
        "trans_date_trans_time": pd.date_range("2023-01-01", periods=n_records, freq="min").strftime("%Y-%m-%d %H:%M:%S"),
        "cc_num": [f"400012345678{i:04d}" for i in range(n_records)],
        "merchant": [f"fraud_merch_{c}" for c in chosen_cats],
        "category": chosen_cats,
        "amt": amt,
        "first": "John",
        "last": "Doe",
        "gender": "M",
        "street": "123 Main St",
        "city": "Sample City",
        "state": "CA",
        "zip": 90001,
        "lat": 34.05,
        "long": -118.24,
        "city_pop": 500000,
        "job": "Professional",
        "dob": "1980-01-01",
        "trans_num": [f"txn_{i}" for i in range(n_records)],
        "unix_time": np.arange(1672531199, 1672531199 + n_records * 60, 60),
        "merch_lat": 34.05,
        "merch_long": -118.24,
        "is_fraud": is_fraud
    })
    
    df.to_csv(filepath, index=False)
    print(f"Generated fraud dataset at {filepath} with {len(df)} transactions. Total fraud cases: {is_fraud.sum()} ({is_fraud.mean()*100:.2f}%)")

def generate_inventory_dataset(filepath="inventory_sales.csv", seed=57):
    if os.path.exists(filepath):
        print(f"Dataset {filepath} already exists. Using existing file.")
        return
        
    np.random.seed(seed)
    products = [
        "USB-C Charging Cable",
        "Lightning Charging Cable",
        "AAA Batteries (4-pack)",
        "AA Batteries (4-pack)",
        "Wired Headphones",
        "Apple Airpods Headphones",
        "Bose SoundSport Headphones",
        "27in FHD Monitor",
        "27in 4K Gaming Monitor",
        "34in Ultrawide Monitor",
        "ThinkPad Laptop",
        "Macbook Pro Laptop",
        "iPhone",
        "Google Phone",
        "Flatscreen TV",
        "20in Monitor",
        "LG Dryer",
        "LG Washing Machine",
        "Vareebadd Phone"
    ]
    
    base_prices = {
        "USB-C Charging Cable": 11.95,
        "Lightning Charging Cable": 14.95,
        "AAA Batteries (4-pack)": 2.99,
        "AA Batteries (4-pack)": 3.84,
        "Wired Headphones": 11.99,
        "Apple Airpods Headphones": 150.00,
        "Bose SoundSport Headphones": 99.99,
        "27in FHD Monitor": 149.99,
        "27in 4K Gaming Monitor": 389.99,
        "34in Ultrawide Monitor": 379.99,
        "ThinkPad Laptop": 999.99,
        "Macbook Pro Laptop": 1700.00,
        "iPhone": 700.00,
        "Google Phone": 600.00,
        "Flatscreen TV": 300.00,
        "20in Monitor": 109.99,
        "LG Dryer": 600.00,
        "LG Washing Machine": 600.00,
        "Vareebadd Phone": 400.00
    }
    
    records = []
    # Generate 12 months of sales records (similar to Kaggle electronics sales data)
    for month in range(1, 13):
        for prod in products:
            # Monthly sales count
            price = base_prices[prod] * (1.0 + np.random.uniform(-0.03, 0.03))
            n_orders = np.random.randint(15, 60)
            for _ in range(n_orders):
                qty = np.random.choice([1, 2, 3, 4, 5], p=[0.75, 0.15, 0.05, 0.03, 0.02])
                day = np.random.randint(1, 29)
                date_str = f"2023-{month:02d}-{day:02d} 12:00:00"
                records.append({
                    "Order ID": np.random.randint(100000, 999999),
                    "Product": prod,
                    "Quantity Ordered": qty,
                    "Cost per Unit": round(price, 2),
                    "Order Date": date_str
                })
                
    df = pd.DataFrame(records)
    df.to_csv(filepath, index=False)
    print(f"Generated inventory sales dataset at {filepath} with {len(df)} orders across 12 months.")

if __name__ == "__main__":
    generate_fraud_dataset()
    generate_inventory_dataset()
