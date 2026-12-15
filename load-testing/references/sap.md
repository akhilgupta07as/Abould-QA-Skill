# SAP
| What | k6 |
|---|---|
| Fiori apps (their OData calls), OData, REST, SOAP, BTP APIs | Yes |
| SAP GUI (DIAG protocol), RFC/BAPI called directly | No. Use a tool with SAP protocol support, such as LoadRunner |

Say this up front so nobody expects a SAP GUI result from k6.

- Capture Fiori calls from the browser Network tab. `$batch` requests need the full multipart body copied into `body`, with its `Content-Type` header.
- OData writes need a CSRF token. Set `sap_csrf_path` to the service root (e.g. `/sap/opu/odata/sap/ZSERVICE_SRV/`). The script fetches it once per user and keeps the session cookies.
- Basic login: header `"Authorization": "Basic ${SAP_BASIC}"`, where `SAP_BASIC` is base64 of `user:password`. SSO/SAML logins usually need a technical test user from the SAP team.
- Use several test users and varied document numbers. One user causes locks and cached results.
- Writes create real documents. Use a QA system, never production.
- Agree the window with the Basis team and ask them to watch ST03N, SM50/SM66, ST22 and SM12 during the run.
- For SAP-hosted or cloud systems, check the contract or provider policy on load testing first.
