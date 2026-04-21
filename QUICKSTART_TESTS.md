 # Quick Start Guide - Running Tests

## Prerequisites
- Python 3.11 installed
- Virtual environment activated

## Step 1: Install Test Dependencies

```bash
cd /mnt/c/Users/tanishqmittal/Downloads/Retail_Management
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install pytest pytest-asyncio pytest-cov httpx aiosqlite
```

## Step 2: Run All Tests

```bash
cd intelliretail
pytest tests/ -v
```

## Step 3: View Coverage Report

```bash
pytest tests/ --cov=backend --cov-report=html
# Open htmlcov/index.html in your browser
```

## Quick Commands

```bash
# Run all tests
pytest tests/

# Run specific test file
pytest tests/test_auth.py -v

# Run specific test
pytest tests/test_auth.py::TestRegistration::test_register_customer_success -v

# Run with coverage
pytest tests/ --cov=backend --cov-report=term-missing

# Run and stop on first failure
pytest tests/ -x

# Run failed tests only
pytest tests/ --lf

# Show test durations
pytest tests/ --durations=10
```

## Expected Output

You should see output like:
```
========================================= test session starts =========================================
platform linux -- Python 3.11.x, pytest-8.1.1, pluggy-1.6.0
rootdir: /path/to/intelliretail
configfile: pytest.ini
plugins: asyncio-0.23.6, cov-4.1.0
collected 98 items

tests/test_auth.py::TestRegistration::test_register_customer_success PASSED                    [  1%]
tests/test_auth.py::TestRegistration::test_register_vendor_success PASSED                      [  2%]
...
========================================= 98 passed in 15.23s =========================================
```

## Troubleshooting

### If you see import errors:
```bash
export PYTHONPATH="${PYTHONPATH}:$(pwd)"
```

### If async tests fail:
```bash
pip install --upgrade pytest-asyncio
```

### If database tests fail:
```bash
pip install aiosqlite
```

## Next Steps

1. Review TEST_DOCUMENTATION.md for detailed information
2. Run tests before every commit
3. Add new tests when adding features
4. Maintain test coverage above 80%
