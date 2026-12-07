import sqlalchemy as sa
from sqlalchemy.orm import sessionmaker

from config.settings import settings

# One engine for the whole process. It owns the connection pool, so creating a
# second one would open a second pool against the same database.
db = sa.create_engine(settings.db.url.get_secret_value(), client_encoding="utf8")

# One session factory, built here rather than in every repository. Each call to
# Session() still hands out a fresh, independent session - what is shared is the
# configuration and the pool underneath, not the session itself.
Session = sessionmaker(bind=db)
