# Sales Tracking & Bestsellers Guide

## How Sales Are Recorded in IntelliRetail

### Method 1: Manual Sale Recording (Walk-in/Cash Sales)

**Location:** Vendor Portal → Inventory

**Steps:**
1. Go to Inventory page
2. Find your product in the list
3. Under "Record Sale" section:
   - Enter customer name (optional)
   - Click "Record Sale" button
4. System automatically:
   - Creates an Order record (status: "delivered")
   - Deducts 1 unit from inventory
   - Creates alert if stock goes below 10 units
   - Updates bestseller rankings

**Use Case:** When you sell products directly to walk-in customers or cash sales that aren't in the system yet.

---

### Method 2: Invoice Upload (Bulk Sales Data)

**Location:** Vendor Portal → Reports → Upload Sales Report

**Steps:**
1. Go to Reports page
2. Click "📥 Download CSV Template" to get correct format
3. Fill CSV with:
   - `product_name` or `product_id`: Product name or UUID
   - `units_sold`: Number of units
   - `revenue`: Total revenue for this product
4. Upload the CSV file
5. Click "📤 Upload & Analyse"
6. System automatically:
   - Creates Order records for each product (status: "delivered")
   - Deducts sold quantities from inventory
   - Creates low-stock alerts if needed
   - Updates bestseller rankings
   - Generates P&L analysis

**Use Case:** When you have sales data from external systems (POS, accounting software) and want to bulk import it.

---

## How Bestsellers Are Calculated

**Location:** Vendor Portal → Best-Sellers

**Ranking Formula:**
```
Score = (0.6 × Units Sold) + (0.4 × Average Rating × 20)
```

**Components:**
- **60% weight:** Total units sold (from all orders)
- **40% weight:** Customer ratings (1-5 stars, multiplied by 20)

**Data Sources:**
1. Manual sales (Record Sale button)
2. Invoice uploads
3. Online orders from customers
4. Customer ratings from "Rate & Review"

**Refresh:**
- Automatic: After invoice upload
- Manual: Click "🔃 Refresh Leaderboard" button

---

## Tracking Your Sales

### Dashboard
**Location:** Vendor Portal → Dashboard

Shows:
- 📊 Total Revenue (this month)
- 📦 Total Units Sold (this month)
- ⭐ Average Rating
- 🏆 #1 Best-Seller

**Auto-refreshes:** After invoice upload

### Inventory
**Location:** Vendor Portal → Inventory

For each product shows:
- Current stock quantity
- Units sold (last 7 days)
- Days until stockout
- Status badge: 🟢 OK / 🟡 Low / 🔴 Critical / ⛔ Out of Stock

**Update Stock:**
1. Click on a product row
2. Enter new quantity
3. Click "Update Stock"

**Record Sale:**
1. Enter customer name (optional)
2. Click "Record Sale"
3. Stock auto-decrements

### Reports
**Location:** Vendor Portal → Reports

Shows:
- P&L Analysis (AI-generated)
- Sales trends
- Top products from uploaded data

---

## Troubleshooting

### Bestsellers Not Updating After Invoice Upload

**Solution:**
1. After uploading invoice, wait for "✅ Invoice uploaded!" message
2. Navigate to Best-Sellers page
3. Click "🔃 Refresh Leaderboard" button
4. Should show: "✅ Loaded X products from database"

**If still empty:**
- Check if your products have any sales (Dashboard → Total Units Sold)
- Verify invoice CSV had correct product names/IDs
- Try uploading invoice again

### Complaints Not Showing

**Solution:**
1. Go to Complaint Inbox
2. Set filters to "all" (status and priority)
3. Click "🔃 Reload / Apply Filters"

**If still empty:**
- Verify customers have submitted complaints (ask customer to try again)
- Check that products in complaints belong to your vendor account
- Complaints only show for YOUR products, not other vendors

### Inventory Not Updating

**After Manual Sale:**
- Stock decrements immediately
- Check "Units Sold (7 days)" column

**After Invoice Upload:**
- Stock auto-deducts based on units_sold in CSV
- May go negative if invoice shows more sales than stock
- Go to Dashboard, click refresh to see updated numbers

---

## Complete Sales Workflow Example

**Scenario:** You sold 5 Bluetooth Speakers today (walk-in) and want to track them.

### Option A: Manual Entry (Quick)
1. Go to Inventory
2. Find "Bluetooth Speaker"
3. Click "Record Sale" 5 times (once per unit)
   - OR update stock: reduce by 5 manually

### Option B: Invoice Upload (Bulk)
1. Create CSV:
   ```csv
   product_name,units_sold,revenue
   Bluetooth Speaker,5,12500
   ```
2. Go to Reports → Upload
3. Upload CSV
4. System creates 5 order records automatically

### Result:
- ✅ Dashboard shows +5 units sold
- ✅ Inventory shows stock reduced by 5
- ✅ Bestsellers ranking updates
- ✅ If stock < 10: Alert created

---

## Quick Reference

| What You Want | Where to Go | Action |
|---------------|-------------|---------|
| Record 1 sale | Inventory | Record Sale button |
| Record many sales | Reports → Upload | Upload CSV invoice |
| See top products | Best-Sellers | View leaderboard |
| Check stock levels | Inventory | View list |
| Update stock qty | Inventory | Update Stock button |
| View complaints | Complaint Inbox | Filter & reply |
| See total revenue | Dashboard | View summary |

---

## Pro Tips

1. **Use Invoice Upload for bulk data** - Faster than manual entry
2. **Click Refresh after uploads** - Forces UI to show latest data
3. **Check Dashboard first** - Quick overview of all metrics
4. **Set up regular CSV exports** - From your POS system to upload weekly
5. **Monitor low-stock alerts** - In Inventory page, look for 🔴 badges
