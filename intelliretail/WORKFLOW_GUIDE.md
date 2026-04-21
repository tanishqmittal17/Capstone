# IntelliRetail - Complete Workflow Guide

## 📋 Overview
IntelliRetail is a dual-portal retail AI platform with vendor and customer portals, featuring automated inventory management, sales tracking, and AI-powered insights.

---

## 🔄 Complete Sales & Inventory Workflow

### 1. Invoice Upload → Order Creation → Bestsellers Update

When a vendor uploads an invoice CSV in **Sales Reports**:

#### Step 1: Invoice Processing
```
Vendor uploads CSV → Backend extracts products & quantities
                  → AI or fallback parser extracts:
                     - Product names
                     - Units sold
                     - Revenue per product
                     - Date range
```

#### Step 2: Order Creation (NEW)
```
For each product in invoice:
  1. Find existing product by name (case-insensitive match)
  2. If not found → Create new product automatically
  3. Create Order record (status: "delivered", linked to system customer)
  4. Create OrderItem record with quantity and unit price
  5. Update inventory (deduct sold quantity from stock)
```

#### Step 3: Inventory Update & Alerts
```
After order creation:
  1. Product.stock_qty = Product.stock_qty - units_sold
  2. If stock_qty < 10 units:
     → Create InventoryAlert (type: "low_stock")
     → Alert visible in Dashboard and Inventory page
```

#### Step 4: Bestsellers Automatic Update
```
Bestsellers query uses Order & OrderItem tables:
  - Counts units_sold from OrderItem.quantity
  - Includes invoice-created orders
  - Ranks by: 60% units_sold + 40% avg_rating
  
Result: Invoice upload automatically updates bestsellers!
```

---

## 📊 How Bestsellers Are Calculated

### Query Logic
```sql
SELECT p.id, p.name,
       SUM(oi.quantity) AS units_sold,
       AVG(pr.stars) AS avg_rating,
       (0.6 * units_sold) + (0.4 * avg_rating * 20) AS score
FROM products p
LEFT JOIN order_items oi ON oi.product_id = p.id
LEFT JOIN orders o ON o.id = oi.order_id
LEFT JOIN product_ratings pr ON pr.product_id = p.id
WHERE p.vendor_id = :vendor_id
GROUP BY p.id
ORDER BY score DESC
LIMIT 10
```

### What This Means
- **60% weight** on actual sales (units sold from ALL orders including invoices)
- **40% weight** on customer ratings
- Orders created from invoice uploads are counted in units_sold
- Real-time: Upload invoice → Bestsellers update immediately

---

## 📦 Inventory Management

### How Stock Gets Updated

#### Manual Stock Update
```
Vendor → Inventory page → Click product → Update Stock
       → PATCH /vendor/inventory/{product_id}/stock
       → Product.stock_qty = new_quantity
```

#### Automatic Stock Deduction (Invoice Upload)
```
Vendor uploads invoice with product "Bluetooth Speaker" × 50 units
  → System finds "Bluetooth Speaker" in products table
  → Current stock: 100 units
  → Creates Order & OrderItem (qty: 50)
  → NEW stock: 100 - 50 = 50 units
  → If stock < 10: Creates alert
```

#### Automatic Stock Deduction (Customer Order)
*Note: Customer orders also deduct stock using the same logic*

---

## 🚨 Low Stock Alerts

### When Alerts Are Created
```
IF Product.stock_qty < 10:
  → Create InventoryAlert
     - Type: "low_stock"
     - Threshold: 10
     - Message: "Low stock alert: {product_name} has only {qty} units remaining"
     - Resolved: False
```

### Where Alerts Appear
1. **Dashboard** - Stock Alerts section shows critical/out-of-stock items
2. **Inventory Page** - Status badges:
   - 🔴 Critical (stock < 10 or < 3 days supply)
   - 🟡 Low (stock < 30 or < 7 days supply)
   - ⛔ Out of Stock (stock = 0)

### Alert Status Calculation
```python
if stock_qty == 0:
    status = "out_of_stock"
elif stock_qty < 10 or days_until_stockout < 3:
    status = "critical"
elif stock_qty < 30 or days_until_stockout < 7:
    status = "low"
else:
    status = "ok"
```

---

## 🔧 Technical Implementation

### Key Files Modified
1. **backend/routers/vendor.py**
   - Added `process_invoice_sales()` function
   - Creates orders from invoice data
   - Updates inventory automatically
   - Creates low-stock alerts

2. **backend/main.py**
   - Removed unused delivery router

### Database Flow
```
Invoice Upload
  ↓
SalesReport table (saved)
  ↓
process_invoice_sales() called
  ↓
For each product in invoice:
  Order table ← new order
  OrderItem table ← new order item
  Product table → stock_qty updated
  InventoryAlert table ← alert if stock < 10
  ↓
Bestsellers query ← now includes new orders
```

---

## 📈 Example Scenario

### Before Invoice Upload
```
Product: Bluetooth Speaker
Stock: 100 units
Orders: 0
Bestseller Rank: Not shown (no sales)
```

### Upload Invoice
```csv
product_name,quantity,unit_price,total_amount,date
Bluetooth Speaker,50,1299,64950,2026-04-15
Air Fryer,30,2499,74970,2026-04-15
```

### After Invoice Upload
```
1. SalesReport created:
   - Period: 2026-04-15
   - Revenue: ₹139,920
   - Orders: 80 units

2. Orders created:
   - Order #1: Bluetooth Speaker × 50 → ₹64,950
   - Order #2: Air Fryer × 30 → ₹74,970

3. Inventory updated:
   - Bluetooth Speaker: 100 → 50 units (ALERT: Below 10? No)
   - Air Fryer: 50 → 20 units (ALERT: Below 10? No)

4. Bestsellers updated:
   - Rank 1: Bluetooth Speaker (50 units sold)
   - Rank 2: Air Fryer (30 units sold)

5. Dashboard shows:
   - Total Revenue: ₹139,920
   - Open Complaints: 0
   - Stock Alerts: None (all above 10)
```

### After More Sales (Stock Goes Low)
```
Another invoice: Bluetooth Speaker × 45 units
  → Stock: 50 - 45 = 5 units
  → ALERT CREATED: "Low stock: Bluetooth Speaker has only 5 units"
  → Dashboard shows: 🔴 Bluetooth Speaker - Critical Stock
  → Bestseller rank increases (now 95 units sold total)
```

---

## 🎯 Quick Actions Now Working

The vendor dashboard quick actions now properly navigate:

### Quick Action Buttons
```
📈 Generate Sales Report → Navigates to Sales Reports page
➕ Add New Product → Navigates to Add Products page
💰 Update Pricing → Navigates to Pricing page
```

### How They Work
```javascript
Button clicked
  ↓
st.session_state["vendor_nav"] = "📈 Sales Reports"
  ↓
st.rerun()
  ↓
Radio button syncs with session_state
  ↓
Shows selected page
```

---

## 🗑️ Removed Unused Files

The following files were removed as they're not used in the project:
1. **backend/finetune.py** - Groq doesn't support fine-tuning (stub file)
2. **package-lock.json** - Empty npm lockfile (no frontend)
3. **backend/routers/delivery.py** - Delivery features not used in Streamlit UI

---

## 💡 Demo Flow for Mentor

### 1. Show Inventory Before Upload
```
Login as vendor → Inventory page
  → Show products with stock (e.g., 100 units each)
```

### 2. Upload Invoice
```
Sales Reports → Upload CSV
  → Use sample CSV with product names matching inventory
  → Show success message
```

### 3. Check Bestsellers
```
Navigate to Bestsellers
  → Products from invoice now appear
  → Ranked by units sold
  → Real-time update demonstrated
```

### 4. Check Inventory Changes
```
Back to Inventory
  → Stock quantities reduced
  → Status badges show (critical/low/ok)
  → Low stock alerts visible if any product < 10 units
```

### 5. Dashboard Overview
```
Dashboard shows:
  ✅ Total revenue from uploaded invoice
  ✅ Top 3 bestsellers (from invoice data)
  ✅ Stock alerts section (if any products low)
  ✅ Quick actions functional
```

---

## 🔑 Key Points for Mentor

1. **Automated Flow**: Upload invoice → Creates orders → Updates inventory → Triggers alerts → Updates bestsellers
2. **Real-time**: No manual intervention needed; everything happens automatically
3. **Intelligent**: Matches products by name, creates new products if needed
4. **Alerts**: Proactive notification when stock goes below 10 units
5. **Scalable**: Same logic works for customer orders and invoice uploads

---

## 📝 Sample CSV for Testing

```csv
product_name,quantity,unit_price,total_amount,date
Bluetooth Speaker,50,1299,64950,2026-04-15
Air Fryer,30,2499,74970,2026-04-15
Smart Watch,25,3999,99975,2026-04-15
```

This will create 3 orders, update stock for 3 products, and show all 3 in bestsellers immediately.
