import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError

from thoth.config import Settings


@pytest.fixture
def settings():
    """Settings for an empty database that is dropped afterwards. The real one isn't touched."""
    url = make_url(Settings().database_url.get_secret_value())
    admin = create_engine(url, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3})
    drop = text("DROP DATABASE IF EXISTS thoth_test WITH (FORCE)")
    try:
        with admin.connect() as db:
            db.execute(drop)
            db.execute(text("CREATE DATABASE thoth_test"))
    except OperationalError:
        pytest.skip("needs Postgres: run `make up` first")
    test_url = url.set(database="thoth_test").render_as_string(hide_password=False)
    yield Settings(_env_file=None, gateway_url="http://gateway/v1", database_url=test_url)
    with admin.connect() as db:
        db.execute(drop)
    admin.dispose()
