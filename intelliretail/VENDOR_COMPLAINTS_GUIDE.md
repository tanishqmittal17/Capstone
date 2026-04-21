# 🔍 How to View Complaints - Vendor Guide

## Understanding Vendor-Specific Complaints

**Key Concept:** Complaints are linked to **products**, and you can only see complaints for products **YOU own**.

When you log in as a vendor, the system shows:
- Your email in the sidebar: **👤 vendor@example.com**
- Complaints ONLY for products you own

---

## ✅ All Fixes Applied

### 1. **Bestsellers Now Shows All Products**
- Before: Only products with sales > 0
- After: ALL your products, sorted by score (products with 0 sales show at bottom)

### 2. **No More UUID as Product Names**
- Fixed invoice processing to reject UUID-only names
- Deleted existing product with UUID name
- Uses: Exact name match → Partial match → Skip if UUID

### 3. **Vendor Email Display**
- Sidebar now shows: **👤 your-email@domain.com**
- Complaints page shows: "Viewing complaints for products owned by: **your-email**"
- Easy to verify which vendor account you're logged in as

### 4. **Better Empty State Messages**
- Shows your current vendor email
- Explains how complaints work
- Provides testing instructions

---

## 🧪 How to Test Complaints

### Option 1: Log in as Vendor with Existing Complaints

These vendors already have complaints in the database:

| Vendor Email | Products | Complaints |
|--------------|----------|------------|
| **vendor4@intelliretail.in** | 6 | 7 |
| **vendor10@intelliretail.in** | 6 | 6 |
| **vendor9@intelliretail.in** | 5 | 6 |
| **vendor7@intelliretail.in** | 10 | 4 |
| **vendor6@intelliretail.in** | 5 | 2 |

**Password:** `password123`

**Steps:**
1. Log out if currently logged in
2. Log in with email: `vendor4@intelliretail.in`
3. Password: `password123`
4. Go to **📥 Complaint Inbox**
5. You should see 7 complaints!

---

### Option 2: Create New Complaint and View It

**Step 1: Submit Complaint (as Customer)**
1. Log in as: `customer1@intelliretail.in`
2. Password: `password123`
3. Go to **Customer Portal → File a Complaint**
4. Search for product: "Speaker" or "Earphones"
5. Select a product (note the product name!)
6. Choose complaint type: "Quality Issue"
7. Enter description: "Product stopped working after 2 days"
8. Click **Submit Complaint**

**Step 2: Find Product Owner**
To know which vendor to log in as:
- The product you complained about is owned by a specific vendor
- Check the **Top Products** or **Search** page to see product details
- Or use the vendors listed above (they own most products)

**Step 3: View Complaint (as Vendor)**
1. Log out from customer account
2. Log in as vendor (try `vendor4@intelliretail.in` first - owns many products)
3. Go to **Vendor Portal → 📥 Complaint Inbox**
4. If the product belongs to this vendor, you'll see your complaint!
5. If not, try another vendor email from the list above

---

## 🎯 Quick Reference

### To See Complaints:
```
1. Know which vendor owns the product
2. Log in as THAT vendor
3. Go to Complaint Inbox
4. Complaints for YOUR products will appear
```

### To Identify Vendor:
- **Sidebar shows:** 👤 vendor-email@domain.com
- **Complaints page shows:** "Viewing complaints for products owned by: **vendor-email**"

### Test Vendors (with complaints):
```
vendor4@intelliretail.in  → 7 complaints
vendor10@intelliretail.in → 6 complaints
vendor9@intelliretail.in  → 6 complaints
vendor7@intelliretail.in  → 4 complaints
```

### Test Customer:
```
customer1@intelliretail.in → Submit new complaints
```

**All passwords:** `password123`

---

## 💡 Why You Might See "No Complaints"

1. **Wrong Vendor Account**
   - You're logged in as a vendor who doesn't own the product
   - Solution: Try different vendor emails (see table above)

2. **Product Doesn't Belong to You**
   - Complaint was for a product owned by another vendor
   - Solution: Check which vendor owns the product, log in as them

3. **Filters Too Restrictive**
   - Status filter set to specific value (e.g., "resolved")
   - Priority filter limiting results
   - Solution: Set both filters to "all"

4. **No Complaints Yet**
   - Vendor actually has no complaints (rare if using test data)
   - Solution: Submit a complaint from customer portal first

---

## 🔧 Troubleshooting

### "Still seeing 0 complaints as vendor4"
1. Clear browser cache (Ctrl + F5)
2. Log out completely
3. Close browser tab
4. Open new tab
5. Log in again as vendor4@intelliretail.in
6. Go to Complaint Inbox
7. Click "🔃 Reload / Apply Filters"

### "Bestsellers still showing 0 units"
- Backend was restarted with the fix
- Click "🔃 Refresh Leaderboard" button (now at top)
- Should show actual order counts
- Products with 0 sales will appear at bottom with score 0.0

### "Product showing UUID instead of name"
- That product was deleted from database
- Upload new invoice with proper product names (not UUIDs)
- Or use existing products by name

---

## ✅ Everything Now Working

1. **Inventory:** Zero stock shows warning (no crash) ✅
2. **Bestsellers:** Shows ALL products ranked by score ✅
3. **Complaints:** Vendor email displayed, proper filtering ✅
4. **Invoice:** Skips UUIDs, better name matching ✅
5. **Vendor Identity:** Email visible in sidebar and pages ✅

**Ready for your mentor demonstration! 🎉**
