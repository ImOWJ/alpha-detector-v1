"""
Test configuration and fixtures
"""
import pytest
import asyncio
from fastapi.testclient import TestClient
from main import app
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

@pytest.fixture
def client():
    """Test client fixture"""
    return TestClient(app)

@pytest.fixture
def test_stock():
    """Test stock fixture"""
    return {
        "code": "005930",
        "name": "삼성전자",
        "market": "KOSPI"
    }

@pytest.fixture
def test_company_name():
    """Test company name fixture"""
    return "삼성전자"

@pytest.fixture
def test_symbol():
    """Test symbol fixture"""
    return "005930"

@pytest.fixture
def test_text():
    """Test text for AI analysis"""
    return "삼성전자가 반도체 공급계약을 체결하여 주가가 상승할 것으로 예상됩니다."
