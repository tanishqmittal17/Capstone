"""
This file tests all IntelliRetail AI agents in isolation.
Each test mocks external APIs (OpenAI, DB) to check agent behavior.
Run with: pytest tests/test_agents.py -v
"""

import asyncio
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ─── RAG AGENT TESTS ──────────────────────────────────────────────────────────

class TestRagAgent:
    """Tests for the RAG agent that answers questions from documents."""

    @pytest.mark.asyncio
    async def test_rag_returns_with_source(self):
        """RAG agent answer must contain a [Source:] citation."""
        from backend.agents.rag_agent import RagAgent

        mock_db = AsyncMock()
        agent = RagAgent()

        # Mock the embedding call.
        with patch("backend.agents.rag_agent.embed_query", return_value=[0.1] * 1536):
            # Mock the chunk search.
            with patch("backend.agents.rag_agent.find_similar_chunks", return_value=[
                {"content": "Returns are accepted within 30 days.", "source_file": "return_policy.txt"}
            ]):
                # Mock the GPT call.
                with patch("backend.agents.rag_agent._openai_client") as mock_openai:
                    mock_openai.chat.completions.create = AsyncMock(
                        return_value=MagicMock(
                            choices=[MagicMock(message=MagicMock(content="Returns are accepted within 30 days. [Source: return_policy.txt]"))]
                        )
                    )
                    result = await agent.answer("How do I return a product?", "customer", mock_db)

        assert "source" in result
        assert result["source"] != "none"
        assert "answer" in result

    @pytest.mark.asyncio
    async def test_rag_returns_fallback_when_no_chunks(self):
        """RAG agent should return fallback message when no chunks are found."""
        from backend.agents.rag_agent import RagAgent

        mock_db = AsyncMock()
        agent = RagAgent()

        with patch("backend.agents.rag_agent.embed_query", return_value=[0.1] * 1536):
            with patch("backend.agents.rag_agent.find_similar_chunks", return_value=[]):
                result = await agent.answer("Random question", "customer", mock_db)

        assert "support" in result["answer"].lower() or "information" in result["answer"].lower()


# ─── SQL AGENT TESTS ──────────────────────────────────────────────────────────

class TestSqlAgent:
    """Tests for the SQL agent that converts questions to database queries."""

    @pytest.mark.asyncio
    async def test_sql_safe_query_only(self):
        """SQL agent must reject queries containing UPDATE, DELETE, or DROP."""
        from backend.agents.sql_agent import validate_sql_is_safe

        assert validate_sql_is_safe("SELECT * FROM orders WHERE id = '123'") is True
        assert validate_sql_is_safe("UPDATE orders SET status = 'cancelled'") is False
        assert validate_sql_is_safe("DELETE FROM products") is False
        assert validate_sql_is_safe("DROP TABLE users") is False

    @pytest.mark.asyncio
    async def test_sql_returns_summary(self):
        """SQL agent must return a summary string for valid results."""
        from backend.agents.sql_agent import SqlAgent

        mock_db = AsyncMock()
        agent = SqlAgent()
        user_context = {"user_id": str(uuid.uuid4()), "user_role": "customer", "store_id": ""}

        with patch("backend.agents.sql_agent.generate_sql_query", return_value="SELECT * FROM orders LIMIT 5"):
            with patch("backend.agents.sql_agent.run_sql_query", return_value=[{"id": "123", "status": "delivered"}]):
                with patch("backend.agents.sql_agent.summarize_results", return_value="You have 1 delivered order."):
                    result = await agent.query("Show my orders", user_context, mock_db)

        assert "summary" in result
        assert isinstance(result["summary"], str)

    @pytest.mark.asyncio
    async def test_sql_rejects_dangerous_query(self):
        """SQL agent returns safe message when generated SQL is dangerous."""
        from backend.agents.sql_agent import SqlAgent

        mock_db = AsyncMock()
        agent = SqlAgent()
        user_context = {"user_id": "123", "user_role": "customer", "store_id": ""}

        with patch("backend.agents.sql_agent.generate_sql_query", return_value="DELETE FROM users"):
            result = await agent.query("Delete all users", user_context, mock_db)

        assert "cannot make changes" in result["summary"].lower() or "only read" in result["summary"].lower()


# ─── VISION AGENT TESTS ───────────────────────────────────────────────────────

class TestVisionAgent:
    """Tests for the Vision agent that reads images and PDFs."""

    @pytest.mark.asyncio
    async def test_vision_receipt_extracts_total(self):
        """Vision agent reading a receipt image must return a total field."""
        from backend.agents.vision_agent import VisionAgent

        agent = VisionAgent()
        fake_image_bytes = b"fake_image_data"
        mock_extracted = {"vendor": "Test Store", "date": "2025-01-15", "total": 499.0, "items": []}

        with patch("backend.agents.vision_agent._openai_client") as mock_openai:
            mock_openai.chat.completions.create = AsyncMock(
                return_value=MagicMock(
                    choices=[MagicMock(message=MagicMock(content=json.dumps(mock_extracted)))]
                )
            )
            with patch("backend.agents.vision_agent.upload_file_to_s3", return_value=("https://s3.example.com/file.jpg", "uploads/file.jpg")):
                result = await agent.read_image(fake_image_bytes, "receipt")

        assert "extracted_data" in result
        assert result["extracted_data"].get("total") is not None

    @pytest.mark.asyncio
    async def test_vision_product_photo_returns_issue_visible(self):
        """Vision agent reading a product photo must return issue_visible field."""
        from backend.agents.vision_agent import VisionAgent

        agent = VisionAgent()
        fake_image_bytes = b"fake_product_image"
        mock_extracted = {"product_description": "A blender", "issue_visible": True, "issue_description": "Cracked lid", "severity": "moderate"}

        with patch("backend.agents.vision_agent._openai_client") as mock_openai:
            mock_openai.chat.completions.create = AsyncMock(
                return_value=MagicMock(
                    choices=[MagicMock(message=MagicMock(content=json.dumps(mock_extracted)))]
                )
            )
            with patch("backend.agents.vision_agent.upload_file_to_s3", return_value=("https://s3.example.com/photo.jpg", "uploads/photo.jpg")):
                result = await agent.read_image(fake_image_bytes, "product_photo")

        assert "extracted_data" in result
        assert "issue_visible" in result["extracted_data"]


# ─── TICKET AGENT TESTS ───────────────────────────────────────────────────────

class TestTicketAgent:
    """Tests for the Ticket agent that triages customer complaints."""

    @pytest.mark.asyncio
    async def test_ticket_triage_priority(self):
        """Complaint about a broken/defective product must return high or urgent priority."""
        from backend.agents.ticket_agent import TicketAgent

        agent = TicketAgent()
        mock_triage = {"issue_type": "defective", "priority": "high", "suggested_action": "Send replacement", "customer_message": "We are sorry for the inconvenience."}

        with patch("backend.agents.ticket_agent._openai_client") as mock_openai:
            mock_openai.chat.completions.create = AsyncMock(
                return_value=MagicMock(
                    choices=[MagicMock(message=MagicMock(content=json.dumps(mock_triage)))]
                )
            )
            result = await agent.triage("I received a completely broken product with cracked parts.")

        assert result["priority"] in ("high", "urgent")

    @pytest.mark.asyncio
    async def test_ticket_returns_customer_message(self):
        """Ticket triage must always return a customer_message field."""
        from backend.agents.ticket_agent import TicketAgent

        agent = TicketAgent()
        mock_triage = {"issue_type": "poor_quality", "priority": "medium", "suggested_action": "Contact customer", "customer_message": "We have received your complaint."}

        with patch("backend.agents.ticket_agent._openai_client") as mock_openai:
            mock_openai.chat.completions.create = AsyncMock(
                return_value=MagicMock(
                    choices=[MagicMock(message=MagicMock(content=json.dumps(mock_triage)))]
                )
            )
            result = await agent.triage("The product quality is poor.")

        assert "customer_message" in result
        assert len(result["customer_message"]) > 10


# ─── REPORT AGENT TESTS ───────────────────────────────────────────────────────

class TestReportAgent:
    """Tests for the Report agent that generates vendor sales reports (A2A)."""

    @pytest.mark.asyncio
    async def test_report_agent_returns_chart(self):
        """Report agent must return a chart_json with a bar_chart key."""
        from backend.agents.report_agent import ReportAgent

        agent = ReportAgent()
        sample_data = {
            "total_revenue": 50000.0,
            "total_orders": 100,
            "top_product": "Bluetooth Speaker",
            "products": [{"name": "Bluetooth Speaker", "units": 50, "revenue": 25000}],
        }

        mock_autogen_result = {
            "insights": ["- Top product is Bluetooth Speaker with Rs. 25,000 revenue"],
            "chart_json": {
                "bar_chart": {"x": ["Bluetooth Speaker"], "y": [25000], "type": "bar", "name": "Revenue"},
                "line_chart": {"x": ["Week 1"], "y": [5000], "type": "scatter", "mode": "lines+markers", "name": "Daily Revenue"},
                "kpis": {"total_revenue": 50000.0, "total_orders": 100, "avg_order_value": 500.0, "top_product": "Bluetooth Speaker"},
            }
        }

        with patch("backend.agents.report_agent.run_autogen_conversation_sync", return_value=mock_autogen_result):
            result = await agent.generate_report(sample_data)

        assert "chart_json" in result
        assert "bar_chart" in result["chart_json"]
        assert "insights" in result
