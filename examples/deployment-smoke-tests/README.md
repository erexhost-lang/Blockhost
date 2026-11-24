# BlockHost Deployment Smoke Tests

Each ZIP contains one small application with no secrets and no external runtime
service dependencies. In the dashboard choose **Upload**, select the matching
framework, set the indicated port, then deploy.

| Archive | Framework selection | Internal port | Expected check |
| --- | --- | ---: | --- |
| `static-html.zip` | Static HTML / Nginx | 80 | Page shows `STATIC_HTML_OK` |
| `react-vite.zip` | Static HTML / Nginx | 80 | Page shows `REACT_VITE_OK` |
| `fastapi.zip` | FastAPI | 8000 | `/` shows `FASTAPI_OK`; `/health` returns JSON |
| `nextjs.zip` | Next.js | 3000 | Page shows `NEXTJS_OK` |

Use unique application identifiers such as `upload-static-html` and
`upload-fastapi`. Open each deployment's Build logs first, then visit its public
URL and check Runtime logs if the page does not respond.

Django and PHP are intentionally omitted because their buildpacks are not
implemented in this BlockHost version. The archives test source upload/build;
they do not require GitHub access.
