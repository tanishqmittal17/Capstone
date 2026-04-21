# Testing Guide - Invoice Upload to Bestsellers Flow

## ✅ What Was Fixed

### 1. **Quick Actions Navigation Error** 
**Problem:** `st.session_state.vendor_nav cannot be modified after the widget with key vendor_nav is instantiated`

**Solution:** Implemented a `nav_intent` pattern that sets navigation target BEFORE the radio widget is created.

```python
# Before (ERROR):
if button_clicked:
    st.session_state["vendor_nav"] = "📈 Sales Reports"  # ❌ Too late!

# After (FIXED):
if button_clicked:
    st.session_state["nav_intent"] = "📈 Sales Reports"  # ✅ Intent set first
    st.rerun()
# On next run, nav_intent is read BEFORE widget creation
```

### 2. **Removed "Generate from Database"**
- Sales Reports page now only shows **Upload Invoice CSV**
- Simpler, cleaner interface
- Focused on real invoice data processing

### 3. **Invoice → Bestsellers Automatic Update**
When you upload an invoice CSV:
1. ✅ Orders are created from invoice data
2. ✅ Inventory is updated (stock reduced)
3. ✅ Low stock alerts created (if stock < 10)
4. ✅ Bestsellers cache is cleared
5. ✅ Dashboard cache is cleared
6. ✅ Bestsellers query now includes invoice orders

---

## 🧪 How to Test the Complete Flow

### Step 1: Prepare Test CSV
Create a file called `test_invoice.csv`:

```csv
product_name,quantity,unit_price,revenue,date
Bluetooth Speaker,50,1299,64950,2026-04-15
Air Fryer,30,2499,74970,2026-04-15
Smart Watch,25,3999,99975,2026-04-15
```

### Step 2: Check Initial State

1. **Login as vendor**
2. **Go to Bestsellers page**
   - Note current bestsellers (or "No sales data yet")
3. **Go to Inventory page**
   - Note stock levels for these products
   - If products don't exist, they'll be auto-created

### Step 3: Upload Invoice

1. **Go to Sales Reports** (📈 Sales Reports)
2. Click **Upload your CSV file**
3. Select `test_invoice.csv`
4. Preview will show (first 5 rows)
5. Click **📤 Upload & Analyse**
6. Wait ~10-30 seconds for processing
7. You should see: ✅ **"Invoice uploaded! Orders created, inventory updated, bestsellers refreshed."**

### Step 4: Verify Bestsellers Updated

1. **Go to Bestsellers page** (🏆 Bestsellers)
2. Should now show:
   ```
   🥇 Smart Watch      - Units Sold: 25 | Score: 15.0
   🥈 Bluetooth Speaker - Units Sold: 50 | Score: 30.0  
   🥉 Air Fryer        - Units Sold: 30 | Score: 18.0
   ```
   (Order may vary based on existing ratings)

### Step 5: Verify Inventory Updated

1. **Go to Inventory page** (📦 Inventory)
2. Check stock quantities:
   - If Bluetooth Speaker was 100 → Now shows 50
   - If Air Fryer was 50 → Now shows 20
   - If Smart Watch was 30 → Now shows 5 (🔴 Critical - alert shown)

### Step 6: Verify Alerts Created

1. **Go to Dashboard** (📊 Dashboard)
2. **Stock Alerts section** should show:
   ```
   🔴 Smart Watch
   Stock: 5 units
   ```
   (Only if stock went below 10)

### Step 7: Verify Orders Created

**Backend verification** (optional):
```sql
-- Check orders table
SELECT * FROM orders 
WHERE customer_id = (
  SELECT id FROM customer_profiles 
  WHERE user_id = (
    SELECT id FROM users 
    WHERE email = 'invoice_orders@system.local'
  )
)
ORDER BY placed_at DESC;

-- Should show 3 orders (one per product in invoice)
```

---

## 🎯 Quick Actions Test

### Test Dashboard → Sales Reports
1. Go to **Dashboard**
2. Click **📈 Upload Sales Report** (under Quick Actions)
3. Should navigate to **Sales Reports page** ✅

### Test Dashboard → Add Products
1. Go to **Dashboard**
2. Click **➕ Add New Product**
3. Should navigate to **Add Products page** ✅

### Test Dashboard → Pricing
1. Go to **Dashboard**
2. Click **💰 Update Pricing**
3. Should navigate to **Pricing page** ✅

---

## 🔍 What Happens Behind the Scenes

### Invoice Upload Process
```
1. User uploads test_invoice.csv
   ↓
2. Streamlit sends to: POST /vendor/reports/upload
   ↓
3. Backend extracts products:
   - Bluetooth Speaker: 50 units, ₹64,950
   - Air Fryer: 30 units, ₹74,970
   - Smart Watch: 25 units, ₹99,975
   ↓
4. process_invoice_sales() called:
   For each product:
     a. Find or create product in database
     b. Create Order (status: "delivered")
     c. Create OrderItem (quantity, unit_price)
     d. Update stock: Product.stock_qty -= units
     e. If stock < 10: Create InventoryAlert
   ↓
5. Streamlit clears caches:
   - best_items (bestsellers)
   - inv_items (inventory)
   - dashboard_data
   ↓
6. User navigates to Bestsellers
   ↓
7. Bestsellers query runs:
   SELECT p.name, SUM(oi.quantity) AS units_sold, ...
   FROM products p
   LEFT JOIN order_items oi ON oi.product_id = p.id
   LEFT JOIN orders o ON o.id = oi.order_id
   WHERE p.vendor_id = :vendor_id
   GROUP BY p.id
   ORDER BY score DESC
   ↓
8. Results include invoice orders! ✅
```

---

## 💡 Expected Results Summary

| Action | Expected Result |
|--------|----------------|
| Upload invoice with 3 products | ✅ Report created with insights |
| Check bestsellers | ✅ Shows 3 products ranked by units sold |
| Check inventory | ✅ Stock reduced by invoice quantities |
| Check dashboard alerts | ✅ Shows products with stock < 10 |
| Click quick action buttons | ✅ Navigates to correct page |

---

## 🐛 Troubleshooting

### Bestsellers Still Empty After Upload
**Fix:** Click **🔃 Refresh** on Bestsellers page or reload the page

### Navigation Buttons Not Working
**Fix:** Restart Streamlit app:
```powershell
# Stop current Streamlit
# Then restart:
streamlit run streamlit_app/streamlit_app.py
```

### Stock Not Updating
**Check:** Ensure backend server is running:
```powershell
python run.py
```

### Orders Not Created
**Verify:** Check backend logs for errors:
```powershell
# Look for "Failed to process invoice sales" message
```

---

## 📊 Sample Expected Output

After uploading the test CSV, your **Bestsellers page** should look like:

```
🏆 Bestsellers - Top 10 Products
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Rank | Product            | Units Sold | Avg Rating | Score
-----|--------------------|-----------:|------------|------
🥇 1  | Bluetooth Speaker  |         50 |       0.0  |  30.0
🥈 2  | Air Fryer          |         30 |       0.0  |  18.0
🥉 3  | Smart Watch        |         25 |       0.0  |  15.0
```

And your **Inventory page** should show:

```
📦 Inventory Intelligence
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Product            | Stock | Status   | Sales (7d) | Days Until Stockout
-------------------|------:|----------|------------|--------------------
Smart Watch        |     5 | 🔴 Critical |         0 |                N/A
Air Fryer          |    20 | 🟡 Low      |         0 |                N/A
Bluetooth Speaker  |    50 | 🟢 OK       |         0 |                N/A
```

---

## ✅ Checklist for Mentor Demo

- [ ] Show empty/initial bestsellers page
- [ ] Upload test_invoice.csv in Sales Reports
- [ ] Show processing message and AI insights
- [ ] Navigate to Bestsellers → Show updated rankings
- [ ] Navigate to Inventory → Show reduced stock
- [ ] Show Dashboard → Stock alerts visible
- [ ] Test quick actions (3 buttons)
- [ ] Explain: "All automated - upload once, everything updates!"
