# Diet Manage Web UI

FastAPI + React interface for the Diet Manage agent.

## Backend

Run from `my_Agent` with the `sxh_envs` environment:

```bash
cd /root/group-shared/digital-human/sunxiaohui/my_Agent
PYTHONPATH=. /root/group-shared/digital-human/conda/envs/sxh_envs/bin/python -m uvicorn Diet_Manage.web.backend.app:app --host 0.0.0.0 --port 8010
```

The food image upload flow expects the local VLM OpenAI-compatible service at `http://127.0.0.1:8000/v1`.

## Frontend

```bash
cd /root/group-shared/digital-human/sunxiaohui/my_Agent/Diet_Manage/web/frontend
npm install
npm run dev
```

Open the Vite URL, usually `http://127.0.0.1:5173`.
