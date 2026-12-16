/* 시장 공포 신호등 대시보드 - 서비스 워커 (Network-First)
 *
 * 원칙
 *  - 실시간 시세를 방해하지 않는다: 외부 도메인(r.jina.ai, open.er-api.com 등)과
 *    data/market.json 은 서비스 워커가 가로채지 않고 무조건 네트워크로 통과시킨다.
 *  - 같은 사이트 문서(index.html)는 항상 네트워크에서 최신 버전을 먼저 받고,
 *    오프라인일 때만 캐시로 폴백한다.
 *  - 새 버전은 install 에서 skipWaiting(), activate 에서 이전 캐시 삭제 + clients.claim()
 *    으로 즉시 자리를 잡는다.
 */
'use strict';

var VERSION = 'v1.1.0';
var CACHE_NAME = 'market-fear-' + VERSION;
var OFFLINE_FALLBACK = './index.html';

var PRECACHE = [
  './',
  './index.html',
  './manifest.webmanifest',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-maskable-192.png',
  './icons/icon-maskable-512.png'
];

/* 실시간 데이터: 서비스 워커 캐시 금지 */
var PASSTHROUGH = [
  'data/market.json'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(function (cache) {
        return cache.addAll(PRECACHE.map(function (u) {
          return new Request(u, { cache: 'reload' });
        }));
      })
      .catch(function () { /* 일부 파일을 못 받아도 설치는 계속 */ })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys()
      .then(function (keys) {
        return Promise.all(keys.map(function (k) {
          if (k !== CACHE_NAME) return caches.delete(k);
          return null;
        }));
      })
      .then(function () { return self.clients.claim(); })
  );
});

function isPassthrough(url, request) {
  if (url.origin !== self.location.origin) return true;            /* 외부 도메인 전부 */
  var path = url.pathname;
  for (var i = 0; i < PASSTHROUGH.length; i++) {
    if (path.indexOf(PASSTHROUGH[i]) >= 0) return true;            /* 실시간 저장본 */
  }
  if (request.headers.has('range')) return true;                   /* 부분 요청 */
  return false;
}

function putInCache(request, response) {
  if (!response || response.status !== 200 || response.type === 'opaque') return;
  var copy = response.clone();
  caches.open(CACHE_NAME).then(function (cache) {
    cache.put(request, copy).catch(function () {});
  }).catch(function () {});
}

/* 네트워크 우선 · 실패하면 캐시 */
function networkFirst(request, fallbackUrl) {
  return fetch(request)
    .then(function (response) {
      if (response && response.ok) putInCache(request, response);
      return response;
    })
    .catch(function () {
      return matchesCached(request).then(function (hit) {
        if (hit) return hit;
        if (fallbackUrl) return caches.match(fallbackUrl, { ignoreSearch: true });
        return new Response('오프라인 상태이며 저장된 사본이 없습니다.', {
          status: 503,
          statusText: 'Offline',
          headers: { 'Content-Type': 'text/plain; charset=utf-8' }
        });
      });
    });
}

/* 쿼리스트링(?v=..., ?t=...)이 달라도 같은 문서를 찾도록 */
function matchesCached(request) {
  return caches.match(request, { ignoreSearch: true }).then(function (hit) {
    if (hit) return hit;
    return caches.match(new Request(request.url.split('?')[0]), { ignoreSearch: true });
  });
}

self.addEventListener('fetch', function (event) {
  var request = event.request;
  if (request.method !== 'GET') return;                            /* 쓰기 요청은 그대로 */

  var url;
  try { url = new URL(request.url); } catch (e) { return; }
  if (url.protocol !== 'http:' && url.protocol !== 'https:') return;

  /* 외부 도메인·실시간 데이터는 손대지 않고 네트워크로 통과 */
  if (isPassthrough(url, request)) return;

  var isDocument = request.mode === 'navigate' || request.destination === 'document';

  if (isDocument) {
    event.respondWith(networkFirst(request, OFFLINE_FALLBACK));
    return;
  }

  /* 같은 사이트의 정적 자원(아이콘·매니페스트 등): 네트워크 우선, 실패 시 캐시 */
  event.respondWith(networkFirst(request));
});

/* 앱이 새 워커로 교체되면 바로 활성화 */
self.addEventListener('message', function (event) {
  if (event.data === 'skip-waiting' || (event.data && event.data.type === 'SKIP_WAITING')) {
    self.skipWaiting();
  }
});
