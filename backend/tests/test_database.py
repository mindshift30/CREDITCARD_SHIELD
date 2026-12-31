from unittest.mock import patch
from app.database import session


def test_database_failure_is_reported():
    with patch.object(session, "get_engine", side_effect=OSError("private driver error")):
        assert session.check_database() is False
