# Mobile apps (APK)
k6 cannot install or tap through an APK. Test the backend the app calls.

1. Get the endpoint list from the developers (API docs or Postman collection). This is the best route.
2. If there is none, capture traffic from a test build on a test device with a proxy (HTTP Toolkit, Charles, mitmproxy). Android 7 and later apps do not trust user certificates by default, so ask for a debug build that does. Certificate pinning also needs to be off in that build.
3. Copy the app's important headers (app version, user agent) into `headers`.
4. Leave out third-party SDK calls (ads, analytics, crash reporting).

Only capture traffic from your own or your client's app, with permission.
App speed on the phone (launch time, memory, battery) is not load testing; use Android Studio Profiler and say it is out of scope.
