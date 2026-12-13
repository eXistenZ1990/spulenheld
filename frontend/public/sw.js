const cacheName="spulenheld-__BUILD__"
const files=__ASSETS__
self.addEventListener("install",event=>event.waitUntil(caches.open(cacheName).then(cache=>cache.addAll(files)).then(()=>self.skipWaiting())))
self.addEventListener("activate",event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith("spulenheld-")&&k!==cacheName).map(k=>caches.delete(k)))).then(()=>self.clients.claim())))
self.addEventListener("fetch",event=>{
 const req=event.request,u=new URL(req.url)
 if(req.method!=="GET"||u.origin!==location.origin||u.pathname.startsWith("/api/"))return
 if(req.mode==="navigate"){
 event.respondWith(fetch(req).catch(()=>caches.match("/")))
 }else if(files.includes(u.pathname))event.respondWith(caches.match(req).then(hit=>hit||fetch(req)))
})
