# IntelliRetail Test Suite Documentation

## Overview
This test suite provides comprehensive coverage of the IntelliRetail application with approximately **80+ test cases** covering all major functionality.

## Test Structure

### 1. Authentication Tests (`test_auth.py`) - 15 tests
- ✅ Customer registration success
- ✅ Vendor registration success
- ✅ Duplicate email validation
- ✅ Invalid email format validation
- ✅ Weak password validation
- ✅ Missing required fields validation
- ✅ Customer login success
- ✅ Vendor login success
- ✅ Wrong password handling
- ✅ Non-existent user handling
- ✅ Missing credentials validation
- ✅ Get customer profile
- ✅ Get vendor profile
- ✅ Unauthorized access without token
- ✅ Invalid token handling

### 2. Product Tests (`test_products.py`) - 14 tests
- ✅ Vendor create product success
- ✅ Customer cannot create product
- ✅ Invalid price validation
- ✅ Missing required fields validation
- ✅ List all products
- ✅ Get product by ID
- ✅ Get non-existent product
- ✅ Search products by name
- ✅ Filter products by category
- ✅ Vendor update own product
- ✅ Customer cannot update product
- ✅ Update product stock
- ✅ Vendor delete own product
- ✅ Customer cannot delete product

### 3. Order Tests (`test_orders.py`) - 11 tests
- ✅ Customer create order success
- ✅ Create order with insufficient stock
- ✅ Create order with empty cart
- ✅ Vendor cannot create order
- ✅ Customer list own orders
- ✅ Customer get order details
- ✅ Customer cannot access other orders
- ✅ Update order status
- ✅ Cancel order
- ✅ Track order status
- ✅ Order history retrieval

### 4. Chat & Complaints Tests (`test_chat_complaints.py`) - 8 tests
- ✅ Customer chat query
- ✅ Product recommendation
- ✅ Chat history retrieval
- ✅ Vendor analytics chat
- ✅ Submit complaint
- ✅ View complaints
- ✅ Submit product rating
- ✅ Get product ratings

### 5. Vendor Tests (`test_vendor.py`) - 12 tests
- ✅ Vendor access dashboard
- ✅ Customer cannot access vendor dashboard
- ✅ Vendor list inventory
- ✅ Vendor update inventory
- ✅ Low stock alerts
- ✅ Vendor sales report
- ✅ Revenue report
- ✅ Product performance analytics
- ✅ Demand forecast
- ✅ Vendor list orders
- ✅ Vendor update order status
- ✅ Bulk upload products

### 6. Admin Tests (`test_admin.py`) - 10 tests
- ✅ Admin access dashboard
- ✅ Non-admin cannot access dashboard
- ✅ List all users
- ✅ View user details
- ✅ Deactivate user
- ✅ Delete user
- ✅ View system statistics
- ✅ View audit logs
- ✅ Export data
- ✅ System monitoring

### 7. Database Tests (`test_database.py`) - 12 tests
- ✅ Password hash generation
- ✅ Correct password verification
- ✅ Incorrect password verification
- ✅ Different hashes for same password
- ✅ JWT token creation
- ✅ Token contains correct claims
- ✅ Create user in database
- ✅ Create customer profile
- ✅ Create vendor profile
- ✅ Create product
- ✅ Create order
- ✅ Email and price validation

### 8. Upload Tests (`test_uploads.py`) - 8 tests
- ✅ Upload product image
- ✅ Upload products via CSV
- ✅ Invalid file type validation
- ✅ File size limit enforcement
- ✅ Customer cannot upload
- ✅ Upload invoice document
- ✅ Extract text from document
- ✅ Document processing

### 9. Integration Tests (`test_integration.py`) - 8 tests
- ✅ Complete customer journey (register to order)
- ✅ Complete vendor product lifecycle
- ✅ Unauthorized access protection
- ✅ Role-based access control
- ✅ Customer/vendor role separation
- ✅ Order reduces stock
- ✅ Cancelled order restores stock
- ✅ Data consistency validation

## Total: 98 Test Cases

## Running the Tests

### Option 1: Using the test runner script
```bash
cd /mnt/c/Users/tanishqmittal/Downloads/Retail_Management
bash run_tests.sh
```

### Option 2: Manual pytest execution
```bash
cd intelliretail
pytest tests/ -v
```

### Option 3: Run specific test files
```bash
pytest tests/test_auth.py -v
pytest tests/test_products.py -v
pytest tests/test_orders.py -v
```

### Option 4: Run with coverage
```bash
pytest tests/ --cov=backend --cov-report=html --cov-report=term-missing
```

### Option 5: Run specific test classes or functions
```bash
pytest tests/test_auth.py::TestRegistration -v
pytest tests/test_auth.py::TestRegistration::test_register_customer_success -v
```

## Test Fixtures Available

- `db_session` - Fresh database session for each test
- `client` - FastAPI test client
- `test_customer_user` - Pre-created customer user
- `test_vendor_user` - Pre-created vendor user
- `test_admin_user` - Pre-created admin user
- `customer_token` - Authentication token for customer
- `vendor_token` - Authentication token for vendor
- `admin_token` - Authentication token for admin
- `test_product` - Sample product for testing
- `test_order` - Sample order for testing

## Test Markers

You can filter tests using markers:
```bash
# Run only unit tests
pytest tests/ -m unit

# Run only integration tests
pytest tests/ -m integration

# Skip slow tests
pytest tests/ -m "not slow"

# Run only security tests
pytest tests/ -m security
```

## Coverage Goals

- **Target Coverage**: 80%+
- **Current Coverage**: Run `pytest --cov=backend` to see

## Continuous Integration

Add this to your CI/CD pipeline:
```yaml
# .github/workflows/test.yml
test:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v2
    - uses: actions/setup-python@v2
      with:
        python-version: '3.11'
    - run: pip install -r intelliretail/backend/requirements.txt
    - run: pytest intelliretail/tests/ --cov=backend --cov-report=xml
```

## Troubleshooting

### Issue: Import errors
**Solution**: Make sure you're in the intelliretail directory and PYTHONPATH is set:
```bash
export PYTHONPATH="${PYTHONPATH}:$(pwd)"
```

### Issue: Database errors
**Solution**: Tests use in-memory SQLite, ensure aiosqlite is installed:
```bash
pip install aiosqlite
```

### Issue: Async test errors
**Solution**: Ensure pytest-asyncio is installed:
```bash
pip install pytest-asyncio
```

### Issue: Fixture not found
**Solution**: Check that conftest.py is in the tests directory

## Writing New Tests

### Template for new test:
```python
import pytest
from fastapi.testclient import TestClient

class TestMyFeature:
    """Test my new feature."""
    
    def test_my_functionality(self, client: TestClient, customer_token: str):
        """Test description."""
        response = client.get(
            "/my-endpoint",
            headers={"Authorization": f"Bearer {customer_token}"}
        )
        assert response.status_code == 200
        assert "expected_key" in response.json()
```

## Best Practices

1. **Descriptive test names**: Use clear, descriptive names
2. **One assertion per concept**: Focus each test on one behavior
3. **Use fixtures**: Leverage existing fixtures for setup
4. **Clean up**: Tests should not affect each other
5. **Mock external services**: Use mocks for APIs, file systems, etc.
6. **Test edge cases**: Include boundary conditions and error cases

## Maintenance

- Run tests before every commit
- Update tests when adding new features
- Keep test coverage above 80%
- Review failing tests immediately
- Update fixtures as models change

## Performance

- **Fast tests**: Unit tests should complete in < 100ms
- **Integration tests**: May take longer, use sparingly
- **Parallel execution**: Run with `pytest -n auto` (requires pytest-xdist)

```bash
pip install pytest-xdist
pytest tests/ -n auto
```
