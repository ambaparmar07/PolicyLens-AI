.PHONY: install dev up down test lint typecheck migrate migration downgrade seed index reindex reconcile search-test search-semantic search-keyword search-hybrid search-reranked benchmark-retrieval tune-alpha ask test-answers answer-history answer-debug create-conversation ask-conversation list-conversations conversation-history test-conversations eval-seed eval-validate eval-retrieval eval-answers eval-conversations eval-security eval-full eval-report eval-baseline eval-ci auth-bootstrap auth-test-user invite-user list-members audit-events test-auth

install:
	python -m pip install -r apps/api/requirements.lock
	npm --prefix apps/web install

dev:
	docker compose up --build

up:
	docker compose up --build -d

down:
	docker compose down

test:
	python -m pytest apps/api
	npm --prefix apps/web run test

lint:
	python -m ruff check --no-cache apps/api
	npm --prefix apps/web run lint

typecheck:
	npm --prefix apps/web run typecheck

migrate:
	cd apps/api && python -m alembic upgrade head

migration:
	cd apps/api && python -m alembic revision --autogenerate -m "$(message)"

downgrade:
	cd apps/api && python -m alembic downgrade -1

seed:
	cd apps/api && python -m scripts.seed

index:
	cd apps/api && python -m scripts.index_documents

reindex:
	cd apps/api && python -m scripts.index_documents --force

reconcile:
	cd apps/api && python -m scripts.reconcile_weaviate --dry-run

search-test:
	powershell -NoProfile -Command "Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/search/semantic -ContentType application/json -Body '{\"query\":\"How much annual leave is provided?\",\"limit\":5,\"document_ids\":[]}'"

search-semantic:
	powershell -NoProfile -Command "Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/search -ContentType application/json -Body '{\"query\":\"employee vacation rules\",\"strategy\":\"semantic\",\"limit\":5}'"

search-keyword:
	powershell -NoProfile -Command "Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/search/keyword -ContentType application/json -Body '{\"query\":\"HR-LEAVE-001\",\"limit\":5}'"

search-hybrid:
	powershell -NoProfile -Command "Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/search -ContentType application/json -Body '{\"query\":\"Section 12.3\",\"strategy\":\"hybrid\",\"limit\":5}'"

search-reranked:
	powershell -NoProfile -Command "Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/search -ContentType application/json -Body '{\"query\":\"employee vacation rules\",\"strategy\":\"hybrid_reranked\",\"limit\":5}'"

benchmark-retrieval:
	cd apps/api && python -m scripts.benchmark_retrieval --workspace-id $(workspace) --queries ../../data/evaluation/retrieval_queries.jsonl

tune-alpha:
	cd apps/api && python -m scripts.tune_hybrid_alpha --workspace-id $(workspace) --queries ../../data/evaluation/retrieval_queries.jsonl

ask:
	powershell -NoProfile -Command "Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/answers -ContentType application/json -Body '{\"question\":\"How many annual leave days are provided?\",\"retrieval_strategy\":\"hybrid_reranked\",\"result_limit\":5}'"

test-answers:
	cd apps/api && python -m scripts.test_grounded_answers --workspace-id $(workspace) --questions ../../data/evaluation/answer_questions.jsonl

answer-history:
	powershell -NoProfile -Command "Invoke-RestMethod -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/answers"

answer-debug:
	powershell -NoProfile -Command "Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/answers/debug -ContentType application/json -Body '{\"question\":\"How many annual leave days are provided?\",\"retrieval_strategy\":\"hybrid_reranked\",\"include_debug\":true}'"

create-conversation:
	powershell -NoProfile -Command "Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/conversations -ContentType application/json -Body '{\"default_retrieval_strategy\":\"hybrid_reranked\"}'"

ask-conversation:
	powershell -NoProfile -Command "Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/conversations/$$env:CONVERSATION_ID/messages -ContentType application/json -Body '{\"question\":\"How many can they carry forward?\"}'"

list-conversations:
	powershell -NoProfile -Command "Invoke-RestMethod -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/conversations"

conversation-history:
	powershell -NoProfile -Command "Invoke-RestMethod -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/conversations/$$env:CONVERSATION_ID/messages"

test-conversations:
	cd apps/api && python -m scripts.test_conversations --workspace-id $(workspace) --dataset ../../data/evaluation/conversation_questions.jsonl

eval-seed:
	cd apps/api && python -m scripts.seed_evaluation_workspace

eval-validate:
	cd apps/api && python -m scripts.validate_evaluation_dataset

eval-retrieval:
	cd apps/api && python -m scripts.evaluate_rag --suite retrieval --fail-on-threshold

eval-answers:
	cd apps/api && python -m scripts.evaluate_rag --suite answers --fail-on-threshold

eval-conversations:
	cd apps/api && python -m scripts.evaluate_rag --suite conversations --fail-on-threshold

eval-security:
	cd apps/api && python -m scripts.evaluate_rag --suite security --fail-on-threshold

eval-full:
	cd apps/api && python -m scripts.evaluate_rag --suite full --deterministic-only --fail-on-threshold --output-json ../../data/evaluation/reports/latest.json --output-html ../../data/evaluation/reports/latest.html

eval-report:
	cd apps/api && python -m scripts.render_evaluation_summary --report ../../data/evaluation/reports/latest.json

eval-baseline:
	cd apps/api && python -m scripts.show_evaluation_baseline

eval-ci:
	docker compose -f docker-compose.yml -f docker-compose.ci.yml up --build --abort-on-container-exit --exit-code-from quality

auth-bootstrap:
	docker compose exec api python -m scripts.bootstrap_workspace_owner --external-subject dev-owner --email owner@example.com

auth-test-user:
	powershell -NoProfile -Command "Invoke-RestMethod -Headers @{Authorization='Bearer dev-owner'} -Uri http://localhost:8000/api/v1/users/me"

invite-user:
	powershell -NoProfile -Command "Invoke-RestMethod -Method Post -Headers @{Authorization='Bearer dev-owner'} -ContentType application/json -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/invitations -Body ('{\"email\":\"' + $$env:INVITEE_EMAIL + '\",\"role\":\"' + $$env:INVITEE_ROLE + '\"}')"

list-members:
	powershell -NoProfile -Command "Invoke-RestMethod -Headers @{Authorization='Bearer dev-owner'} -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/members"

audit-events:
	powershell -NoProfile -Command "Invoke-RestMethod -Headers @{Authorization='Bearer dev-owner'} -Uri http://localhost:8000/api/v1/workspaces/$$env:WORKSPACE_ID/audit-events"

test-auth:
	python -m pytest apps/api/tests/unit/test_identity_security.py apps/api/tests/integration/test_identity_authorization.py
