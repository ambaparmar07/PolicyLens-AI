import random
from locust import HttpUser, TaskSet, between, task


class SearchUserTasks(TaskSet):
    @task(5)
    def search_semantic(self) -> None:
        headers = {"Authorization": "Bearer test-jwt-token"}
        payload = {"query": "annual leave policy requirements", "limit": 5, "strategy": "hybrid_reranked"}
        self.client.post("/api/v1/workspaces/00000000-0000-0000-0000-000000000001/search", json=payload, headers=headers)

    @task(3)
    def generate_answer(self) -> None:
        headers = {"Authorization": "Bearer test-jwt-token"}
        payload = {"question": "How many vacation days are allowed?", "retrieval_strategy": "hybrid_reranked"}
        self.client.post("/api/v1/workspaces/00000000-0000-0000-0000-000000000001/answers", json=payload, headers=headers)

    @task(2)
    def check_health(self) -> None:
        self.client.get("/api/v1/health")


class SearchUser(HttpUser):
    tasks = [SearchUserTasks]
    wait_time = between(0.5, 2.0)


class UploadUserTasks(TaskSet):
    @task(3)
    def upload_document(self) -> None:
        headers = {"Authorization": "Bearer test-jwt-token"}
        doc_num = random.randint(1000, 9999)
        content = f"Policy Document {doc_num}\nSection 1: General provisions.\nSection 2: Compliance requirements.".encode("utf-8")
        files = {"file": (f"policy_{doc_num}.txt", content, "text/plain")}
        self.client.post("/api/v1/workspaces/00000000-0000-0000-0000-000000000001/documents/upload", files=files, headers=headers)

    @task(5)
    def check_active_jobs(self) -> None:
        headers = {"Authorization": "Bearer test-jwt-token"}
        self.client.get("/api/v1/workspaces/00000000-0000-0000-0000-000000000001/document-jobs/active", headers=headers)


class UploadUser(HttpUser):
    tasks = [UploadUserTasks]
    wait_time = between(1.0, 3.0)


class MixedWorkloadUser(HttpUser):
    wait_time = between(0.5, 2.5)

    @task(4)
    def search(self) -> None:
        headers = {"Authorization": "Bearer test-jwt-token"}
        payload = {"query": "security and data retention rules", "limit": 5}
        self.client.post("/api/v1/workspaces/00000000-0000-0000-0000-000000000001/search", json=payload, headers=headers)

    @task(1)
    def upload(self) -> None:
        headers = {"Authorization": "Bearer test-jwt-token"}
        files = {"file": ("mixed_test.txt", b"Mixed workload test document content.", "text/plain")}
        self.client.post("/api/v1/workspaces/00000000-0000-0000-0000-000000000001/documents/upload", files=files, headers=headers)

    @task(2)
    def metrics(self) -> None:
        self.client.get("/metrics")
