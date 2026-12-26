# Kinly Frontend–Backend Integration Guide

This guide is for the backend specialist integrating the Kinly frontend with the Kinly FastAPI backend.

The frontend is a browser-based client. It communicates directly with the backend through REST API requests. It does not maintain its own application database or duplicate backend business logic.

## 1. Technology and API configuration

| Item | Configuration |
|---|---|
| Frontend | React 19, TanStack Start, TypeScript |
| Backend | FastAPI |
| API base URL | `VITE_API_BASE_URL` |
| Default API URL | `http://localhost:8000` |
| API prefix | `/api/v1` |
| Authentication | Bearer token |
| Data format | JSON |
| File uploads | Multipart form data |
| Supported languages | English (`en`) and Arabic (`ar`) |

All API requests are handled through `src/lib/api.ts`. The frontend automatically appends `/api/v1` to the configured backend address. For example: `http://localhost:8000/api/v1/auth/login`.

### Configure the backend URL

Create a `.env.local` file in the frontend root:

```env
VITE_API_BASE_URL=http://localhost:8000
```

For deployment, replace the address with the backend's HTTPS URL. Restart the frontend after changing this variable. Because it is a Vite environment variable, its value is included at build time.

## 2. CORS configuration

The backend must allow requests from the frontend's origin. Configure `ALLOWED_ORIGINS` in the backend environment. For local development:

```env
ALLOWED_ORIGINS=http://localhost:8080
```

For deployment, add the actual frontend domain as well. The frontend sends `Authorization`, `Content-Type`, and `Accept-Language` headers and uses `GET`, `POST`, `PUT`, `PATCH`, and `DELETE` methods. The frontend does not rely on cookie-based authentication.

## 3. Authentication and session management

Authentication is implemented in `src/lib/auth.tsx` and `src/lib/api.ts`.

### Login

**Endpoint:** `POST /api/v1/auth/login`

Expected request:

```json
{
  "identifier": "user@example.com",
  "password": "password"
}
```

The frontend expects the response to contain `access_token`, `refresh_token`, and `user` (with `expires_in` also represented in the shared `AuthTokens` type). The user object must match `User` in `src/lib/types.ts`.

### Registration

**Endpoint:** `POST /api/v1/auth/register`

Expected fields:

- `role` (`family` or `caregiver`)
- `full_name`
- `phone`
- `email`
- `password`
- `language` (`en` or `ar`)

### Token handling

The frontend:

1. Stores the session in browser local storage under `kinly.session`.
2. Sends the access token in the `Authorization: Bearer <access_token>` header.
3. On an HTTP 401 response, attempts `POST /api/v1/auth/refresh` with the refresh token.
4. Saves the rotated token pair and retries the original request once.
5. Signs the user out if refreshing fails.

Only one refresh operation runs at a time because refresh tokens rotate.

### Other authentication endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/login` | Sign in |
| POST | `/auth/register` | Register |
| POST | `/auth/refresh` | Refresh tokens |
| POST | `/auth/logout` | Sign out |
| POST | `/auth/verify-contact` | Verify contact details |
| PATCH | `/auth/me` | Update account information |

## 4. API endpoints used by the frontend

All paths below are relative to `/api/v1`.

| Feature | Methods and endpoints |
|---|---|
| Privacy | `GET /privacy/notice`, `GET /privacy/my-data` |
| Care files | `GET, POST /care-files`; `GET, PUT, DELETE /care-files/{id}` |
| Medications | `GET, POST /care-files/{id}/medications`; `PUT, DELETE /care-files/{id}/medications/{medId}` |
| Care history | `GET /care-files/{id}/history` |
| Handoffs | `GET /care-files/{id}/handoffs`; `POST /handoff/{careFileId}` |
| Access grants | `GET, POST /care-files/{id}/access`; `POST /care-files/{id}/access/{grantId}/revoke` |
| Care requests | `GET, POST /requests`; `GET, PATCH /requests/{id}` |
| Matching | `POST /match` |
| Price estimation | `POST /price` |
| Invitations | `GET /invitations`; `POST /requests/{id}/invitations` |
| Offers | `GET, POST /requests/{id}/offers`; `POST /offers/{id}/accept`, `/decline`, `/withdraw` |
| Bookings | `GET /bookings`, `GET /bookings/{id}` |
| Booking actions | `POST /bookings/{id}/start`, `/complete`, `/cancel`, `/visits`, `/rating` |
| Caregivers | `GET /caregivers`, `GET /caregivers/{id}` |
| Caregiver profile | `GET, PUT /caregivers/me` |
| Verification documents | `GET, POST /caregivers/me/documents` |
| Conversations | `GET, POST /conversations` |
| Messages | `GET, POST /conversations/{id}/messages`; `POST /conversations/{id}/read` |
| Notifications | `GET /notifications`; `PATCH /notifications/{id}/read`; `POST /notifications/read-all` |
| Reports | `POST /reports` |
| Admin statistics | `GET /admin/stats` |
| Admin ML monitoring | `GET /admin/ml-monitoring` |
| Admin verification | `GET /admin/verifications` |
| Admin documents | `GET /admin/verifications/documents/{id}/signed-url` |
| Admin reports | `GET /admin/reports`; `PATCH /admin/reports/{id}` |
| Admin audit logs | `GET /admin/audit-logs` |
| Admin verification decisions | `POST /admin/verifications/{caregiverId}/decision` |
| Admin user suspension | `POST /admin/users/{id}/suspend`, `/unsuspend` |

This table lists routes referenced by the frontend. The backend specialist must verify each route against the current backend implementation and confirm exact request and response schemas. Search `src/` for a route to find the corresponding frontend call and payload.

## 5. Response types and data structures

Frontend API types are maintained in `src/lib/types.ts`. They include `User`, `AuthTokens`, `CareFile`, `Medication`, `Caregiver`, `CareRequest`, `Offer`, `Booking`, `Conversation`, `ChatMessage`, `Notification`, `MatchResult`, `PriceResult`, `Handoff`, `AdminStats`, and `MlMonitoring`.

The backend should return compatible JSON structures.

Important conventions:

- Money values are represented as decimal strings in the relevant response types.
- Dates and timestamps are represented as strings.
- Nullable fields should return `null` where the TypeScript type specifies nullability.
- Paginated responses use this structure:

```json
{
  "items": [],
  "total": 0,
  "limit": 20,
  "offset": 0
}
```

## 6. Error handling

The frontend expects errors in this format:

```json
{
  "error": {
    "code": "some_error_code",
    "message": "English error message",
    "message_ar": "رسالة الخطأ بالعربية",
    "details": {
      "fields": [
        {
          "loc": ["body", "field"],
          "msg": "Validation error"
        }
      ]
    }
  }
}
```

The frontend uses `message` for English, `message_ar` for Arabic, `code` to identify the error, and `details.fields` for validation information. Keep the error structure consistent across endpoints.

## 7. Language support

The frontend supports English and Arabic. Every API request includes `Accept-Language: en` or `Accept-Language: ar`, depending on the selected language. The backend should respect this header when returning localized messages.

## 8. File uploads and verification documents

Caregiver verification documents are uploaded through `POST /api/v1/caregivers/me/documents`. The frontend sends uploads using `multipart/form-data`.

The backend should:

- Accept multipart requests.
- Validate file types and sizes.
- Store documents securely.
- Return document metadata.
- Restrict document access to authorized administrators.
- Provide signed URLs for authorized document viewing.

The frontend also calls `GET /api/v1/admin/verifications/documents/{id}/signed-url`. The returned signed URL must be reachable from the administrator's browser.

## 9. Backend integration requirements

Before declaring integration complete, verify that:

1. Every endpoint used by the frontend exists.
2. Request payloads match the fields sent by the frontend.
3. Response structures match `src/lib/types.ts`.
4. Authentication and refresh-token rotation work correctly.
5. Role-based permissions are enforced by the backend.
6. Caregiver verification and document-access permissions are enforced.
7. CORS allows the deployed frontend origin.
8. Arabic and English responses are supported.
9. File uploads and signed document URLs work.
10. Matching, price-estimation, and handoff responses include the expected result fields and disclaimers.

### Controlled vocabularies

The frontend maintains option lists in `src/lib/vocab.ts`, including areas, governorates, skills, conditions, certifications, weekdays, shift types, mobility levels, and urgency levels. Keep these synchronized with the backend's `backend/app/core/vocabularies.py`. If the backend changes an accepted value, update the frontend vocabulary too.

## 10. Local development

### Backend

Follow the backend repository's README for installation, environment setup, database initialization, and startup. If the backend uses Docker Compose, its startup may look like:

```bash
docker compose up -d --build
```

### Frontend

From the frontend root:

```bash
npm install
```

Create `.env.local`:

```env
VITE_API_BASE_URL=http://localhost:8000
```

Start the frontend:

```bash
npm run dev
```

The local frontend is expected at `http://localhost:8080`.

## 11. Integration testing checklist

- [ ] Frontend can reach the backend.
- [ ] CORS is configured correctly.
- [ ] User registration works.
- [ ] User login works.
- [ ] Access-token authentication works.
- [ ] Refresh-token rotation works.
- [ ] Logout works.
- [ ] Family care-file operations work.
- [ ] Caregiver profile operations work.
- [ ] Caregiver document uploads work.
- [ ] Admin verification works.
- [ ] Matching returns the expected structure.
- [ ] Price estimation returns the expected structure.
- [ ] Offers and bookings work.
- [ ] Conversations and messages work.
- [ ] Notifications work.
- [ ] Arabic and English responses work.
- [ ] Role-based access restrictions are enforced.

## 12. Source files to consult

| File | Responsibility |
|---|---|
| `src/lib/api.ts` | API requests, headers, authentication, refresh handling |
| `src/lib/auth.tsx` | Login, registration, logout, session state |
| `src/lib/types.ts` | API response and data types |
| `src/lib/vocab.ts` | Controlled values shared with the backend |
| `src/lib/ar.ts` | Arabic translations |
| `src/lib/ar-labels.ts` | Arabic labels for API codes |

**Final note:** The frontend is already structured to communicate with the Kinly FastAPI backend. The backend specialist's task is to verify and implement matching API contracts, configure CORS and deployment settings, and test the complete integration. The frontend's expectations do not by themselves prove that every backend endpoint is already implemented.
