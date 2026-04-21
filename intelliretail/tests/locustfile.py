"""
This file is the Locust load test for IntelliRetail's API.
It simulates 50 concurrent users hitting the main endpoints.
Run with: locust -f tests/locustfile.py --headless -u 50 -r 1 --run-time 60s
"""

import random
import uuid

from locust import HttpUser, between, task


# A pool of tokens to reuse across tasks (pre-populated in on_start).
SHARED_CUSTOMER_TOKENS: list[str] = []


class IntelliRetailUser(HttpUser):
    """Simulates a real user making requests to the IntelliRetail API."""

    # Wait between 1 and 3 seconds between each task.
    wait_time = between(1, 3)

    # Store the JWT token for this virtual user.
    auth_token: str = ""
    user_id: str = ""

    def on_start(self) -> None:
        """Register and log in when the user starts. Store the JWT token."""
        email = f"loadtest_{uuid.uuid4().hex[:8]}@test.com"
        password = "loadtest123"

        # Register the user.
        self.client.post("/auth/register", json={
            "email": email,
            "password": password,
            "role": "customer",
            "name": "Load Test User",
            "phone": "9000000000",
        })

        # Log in and save the token.
        login_response = self.client.post("/auth/login", json={
            "email": email,
            "password": password,
        })

        if login_response.status_code == 200:
            response_data = login_response.json()
            self.auth_token = response_data.get("access_token", "")
            self.user_id = response_data.get("user_id", "")

    # Return the authorization header with the stored token.
    def get_auth_headers(self) -> dict:
        """Return the Authorization header for authenticated requests."""
        return {"Authorization": f"Bearer {self.auth_token}"}

    # Task 1 (60% weight): Send a chat message to the AI assistant.
    @task(6)
    def send_chat_message(self) -> None:
        """POST /chat — ask a question to the AI assistant (most common action)."""
        chat_messages = [
            "What is the return policy?",
            "How do I track my order?",
            "What are your delivery options?",
            "Is standard delivery free?",
            "How do I cancel an order?",
        ]
        message = random.choice(chat_messages)

        with self.client.post(
            "/chat/",
            json={"message": message, "session_id": ""},
            headers=self.get_auth_headers(),
            catch_response=True,
            stream=True,
        ) as response:
            if response.status_code not in (200, 201):
                response.failure(f"Chat failed with status {response.status_code}")
            else:
                response.success()

    # Task 2 (40% weight): Search for products.
    @task(4)
    def search_products(self) -> None:
        """GET /products/search — search for products by keyword."""
        search_queries = [
            "bluetooth speaker",
            "yoga mat",
            "air fryer",
            "face serum",
            "laptop stand",
        ]
        query = random.choice(search_queries)

        with self.client.get(
            f"/products/search?q={query}",
            headers=self.get_auth_headers(),
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Search failed with status {response.status_code}")

    # Task 3 (occasional): Check the health endpoint.
    @task(1)
    def check_health(self) -> None:
        """GET /health — verify the API is running."""
        with self.client.get("/health", catch_response=True) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure("Health check failed")

    # Task 4 (occasional): List customer orders.
    @task(2)
    def list_orders(self) -> None:
        """GET /orders/ — list all orders for this customer."""
        with self.client.get(
            "/orders/",
            headers=self.get_auth_headers(),
            catch_response=True,
        ) as response:
            if response.status_code in (200, 404):
                response.success()
            else:
                response.failure(f"Orders list failed: {response.status_code}")
