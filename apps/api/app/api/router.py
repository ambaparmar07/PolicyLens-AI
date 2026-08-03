from fastapi import APIRouter

from app.api.v1.admin_jobs import router as admin_jobs_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.answers import router as answers_router
from app.api.v1.audit import router as audit_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.data_export import router as data_export_router
from app.api.v1.document_chunks import router as document_chunks_router
from app.api.v1.document_jobs import router as document_jobs_router
from app.api.v1.document_versions import router as document_versions_router
from app.api.v1.documents import router as documents_router
from app.api.v1.evaluations import router as evaluations_router
from app.api.v1.health import router as health_router
from app.api.v1.indexing import router as indexing_router
from app.api.v1.invitations import router as invitations_router
from app.api.v1.memberships import router as memberships_router
from app.api.v1.search import router as search_router
from app.api.v1.users import router as users_router
from app.api.v1.workspaces import router as workspaces_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(users_router, tags=["users"])
api_router.include_router(workspaces_router, tags=["workspaces"])
api_router.include_router(memberships_router, tags=["memberships"])
api_router.include_router(invitations_router, tags=["invitations"])
api_router.include_router(audit_router, tags=["audit"])
api_router.include_router(documents_router, tags=["documents"])
api_router.include_router(document_versions_router, tags=["document versions"])
api_router.include_router(document_jobs_router, tags=["document jobs"])
api_router.include_router(admin_jobs_router, tags=["admin document processing"])
api_router.include_router(analytics_router, tags=["analytics"])
api_router.include_router(data_export_router, tags=["data export"])

api_router.include_router(document_chunks_router, tags=["document chunks"])
api_router.include_router(indexing_router, tags=["indexing"])

api_router.include_router(search_router, tags=["search"])
api_router.include_router(answers_router, tags=["answers"])
api_router.include_router(conversations_router, tags=["conversations"])
api_router.include_router(evaluations_router, tags=["evaluations"])
