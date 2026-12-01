import os

# Isolate tests from the local development leads.db
os.environ["DATABASE_URL"] = "sqlite:///./test_leads.db"

import pytest
from app.database import Base, engine


@pytest.fixture(autouse=True, scope="session")
def setup_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if os.path.exists("test_leads.db"):
        os.remove("test_leads.db")
