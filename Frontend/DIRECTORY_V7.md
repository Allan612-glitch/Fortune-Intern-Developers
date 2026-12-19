# Master directory V7

The owner supplied the document as the sole Campus Chapters directory source. Only its 14 institutions belong in the starting list. The public seed contains 53 named executives, exact documented roles and duties, and notes for Ho Technical University and Pentecost University instead of fictitious people. Missing contact values remain blank.

## Deployment and private import

1. Deploy backend and frontend changes in this pull request.
2. Check public `GET /api/chapters`: executive email and phone must be empty. Protected `GET /api/chapters/admin` must reject non-admins.
3. Sign in as an administrator, open Campus Chapters > Import Directory and load the privately delivered JSON. It is not in this repository.
4. Preview: expect 14 chapters and 53 named executives. Apply Import confirms complete replacement. Wait for “Chapter directory saved.” and reload.

The JSON replaces all old chapters/boards. It does not delete existing chapter-position applications. No contacts are included in the committed document seed; do not add the private JSON or original Word document to this public repository.

Local verification: backend privacy tests, full-directory import/list tests, frontend typecheck/lint/build, and a browser import using mocked server responses. Live import is pending an authorised admin session.
