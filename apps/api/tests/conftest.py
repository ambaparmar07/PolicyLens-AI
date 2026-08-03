import os

os.environ["APP_ENVIRONMENT"] = "test"
os.environ["AUTH_PROVIDER"] = "development"
os.environ["AUTH_DEVELOPMENT_ENABLED"] = "true"
os.environ["AUTH_REQUIRED"] = "false"
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
os.environ["CELERY_TASK_EAGER_PROPAGATES"] = "true"

test_database_url = os.getenv("TEST_DATABASE_URL")
if test_database_url:
    os.environ["DATABASE_URL"] = test_database_url
else:
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql://policylens:test@localhost:5432/policylens_test",
    )
os.environ.setdefault("WEAVIATE_URL", "http://localhost:8080")
