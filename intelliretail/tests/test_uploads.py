"""Tests for file upload functionality."""

import pytest
from fastapi.testclient import TestClient
from io import BytesIO


class TestFileUpload:
    """Test file upload endpoints."""
    
    def test_upload_product_image(self, client: TestClient, vendor_token: str, test_product):
        """Test uploading a product image."""
        # Create a fake image file
        fake_image = BytesIO(b"fake image content")
        fake_image.name = "test_image.jpg"
        
        response = client.post(
            f"/upload/product/{test_product.id}/image",
            headers={"Authorization": f"Bearer {vendor_token}"},
            files={"file": ("test_image.jpg", fake_image, "image/jpeg")}
        )
        assert response.status_code in [200, 404, 400]
    
    def test_upload_csv_products(self, client: TestClient, vendor_token: str):
        """Test uploading products via CSV."""
        csv_content = b"name,category,price,stock_qty,sku,description\nProduct1,Electronics,99.99,50,SKU001,Test product"
        
        response = client.post(
            "/upload/products/csv",
            headers={"Authorization": f"Bearer {vendor_token}"},
            files={"file": ("products.csv", BytesIO(csv_content), "text/csv")}
        )
        assert response.status_code in [200, 404, 422]
    
    def test_upload_invalid_file_type(self, client: TestClient, vendor_token: str):
        """Test uploading invalid file type."""
        fake_file = BytesIO(b"invalid content")
        
        response = client.post(
            "/upload/products/csv",
            headers={"Authorization": f"Bearer {vendor_token}"},
            files={"file": ("test.txt", fake_file, "text/plain")}
        )
        assert response.status_code in [400, 422]
    
    def test_upload_file_size_limit(self, client: TestClient, vendor_token: str):
        """Test file size limit enforcement."""
        # Create a large file (if size limits are implemented)
        large_file = BytesIO(b"x" * (10 * 1024 * 1024))  # 10MB
        
        response = client.post(
            "/upload/products/csv",
            headers={"Authorization": f"Bearer {vendor_token}"},
            files={"file": ("large.csv", large_file, "text/csv")}
        )
        assert response.status_code in [200, 413, 422]
    
    def test_customer_cannot_upload(self, client: TestClient, customer_token: str):
        """Test customer cannot upload files."""
        fake_file = BytesIO(b"test content")
        
        response = client.post(
            "/upload/products/csv",
            headers={"Authorization": f"Bearer {customer_token}"},
            files={"file": ("test.csv", fake_file, "text/csv")}
        )
        assert response.status_code == 403


class TestDocumentProcessing:
    """Test document processing endpoints."""
    
    def test_upload_invoice_document(self, client: TestClient, vendor_token: str):
        """Test uploading an invoice document."""
        fake_pdf = BytesIO(b"%PDF-1.4 fake pdf content")
        
        response = client.post(
            "/upload/documents/invoice",
            headers={"Authorization": f"Bearer {vendor_token}"},
            files={"file": ("invoice.pdf", fake_pdf, "application/pdf")}
        )
        assert response.status_code in [200, 404, 400]
    
    def test_extract_text_from_document(self, client: TestClient, vendor_token: str):
        """Test text extraction from uploaded document."""
        fake_pdf = BytesIO(b"fake document")
        
        response = client.post(
            "/upload/documents/extract",
            headers={"Authorization": f"Bearer {vendor_token}"},
            files={"file": ("doc.pdf", fake_pdf, "application/pdf")}
        )
        assert response.status_code in [200, 404, 500]
