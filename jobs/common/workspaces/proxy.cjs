/* Owned ingress adapter around the lockfile-pinned configurable-http-proxy CLI.
 * Keep its routing, TLS, authenticated API, Host and WebSocket behavior intact.
 * Harden only HTTP servers created in this dedicated process, before listeners.
 */
"use strict";
const http = require("node:http");
const https = require("node:https");
const fs = require("node:fs");
const { pathToFileURL } = require("node:url");

const MAX_BODY = 64 * 1024 * 1024;
const MAX_HEADERS = 16384;
const MAX_URI = 8192;

function policy(method, uri) {
  const path = decodeURIComponent(new URL(uri, "http://proxy.invalid").pathname)
    .replace(/\/dashboard\/sessions\/[0-9a-f]{32}\//, "/dashboard/");
  const projects = path.startsWith("/hub/api/projects") || path.startsWith("/hub/projects/");
  let bytes = MAX_BODY;
  if (path.startsWith("/hub/")) bytes = 4100000;
  if (path.startsWith("/hub/api/collaboration/")) {
    bytes = path.endsWith("/authorize") ? 128 : 4100000;
  } else if (path.startsWith("/hub/api/dashboards/")) {
    bytes = path.endsWith("/authorize") ? 256 : 1024;
  } else if (["/hub/api/workspaces", "/hub/dashboards/", "/hub/login",
               "/hub/api/oauth2/authorize", "/api/routes"].some(p => path.startsWith(p))) {
    bytes = 8192;
  }
  if (path.includes("/api/collaboration/session/")) bytes = 512;
  if (projects) bytes = 128000;
  if (path.endsWith("/dashboard/api/kernel/set_ui_element_value")) bytes = 32768;
  const json = ["POST", "PUT", "PATCH"].includes(method) && (
    ["/hub/api/workspaces", "/hub/api/collaboration/", "/hub/api/dashboards/", "/hub/api/projects", "/api/routes"].some(p => path.startsWith(p)) ||
    path.includes("/api/collaboration/session/") ||
    path.endsWith("/dashboard/api/kernel/set_ui_element_value"));
  return { bytes, json, hub: path.startsWith("/hub/"),
    session: method === "PUT" && path.includes("/api/collaboration/session/"),
    formBytes: projects ? 128000 : 8192 };
}

function preflight(req) {
  if (Buffer.byteLength(req.url) > MAX_URI || req.rawHeaders.length > 200) return 431;
  const seen = new Set();
  for (let i = 0; i < req.rawHeaders.length; i += 2) {
    const name = req.rawHeaders[i].toLowerCase();
    if (["host", "content-type", "content-encoding", "content-length", "expect", "authorization", "origin", "transfer-encoding"].includes(name)) {
      if (seen.has(name)) return 400;
      seen.add(name);
    }
  }
  if ((req.headers["content-encoding"] || "identity").trim().toLowerCase() !== "identity") return 415;
  if ((req.headers["transfer-encoding"] || "chunked").trim().toLowerCase() !== "chunked") return 400;
  let limit;
  try { limit = policy(req.method, req.url); } catch { return 400; }
  const mime = (req.headers["content-type"] || "").toLowerCase().replaceAll(" ", "");
  const jsonType = ["application/json", "application/json;charset=utf-8"].includes(mime);
  const nativeSession = limit.session && mime === "text/plain;charset=utf-8";
  if (limit.json && !jsonType && !nativeSession) return 415;
  if ((req.headers["transfer-encoding"] || Number(req.headers["content-length"]) > 0) &&
      limit.hub && !["application/json", "application/json;charset=utf-8"].includes(mime)) {
    if (!["application/x-www-form-urlencoded", "application/x-www-form-urlencoded;charset=utf-8"].includes(mime)) return 415;
    limit.bytes = Math.min(limit.bytes, limit.formBytes);
  }
  if (req.headers["content-length"] && Number(req.headers["content-length"]) > limit.bytes) return 413;
  return limit;
}

function install({ headerTimeout = 10000, bodyTimeout = 30000 } = {}) {
  if (headerTimeout <= 0 || headerTimeout > 10000 || bodyTimeout <= 0 || bodyTimeout > 30000) {
    throw new Error("invalid proxy ingress bounds");
  }
  for (const module of [http, https]) {
    const create = module.createServer;
    module.createServer = function (options, listener) {
      if (typeof options === "function") { listener = options; options = {}; }
      const server = create.call(this, {
        ...options, maxHeaderSize: MAX_HEADERS, headersTimeout: headerTimeout, handshakeTimeout: headerTimeout,
        requestTimeout: bodyTimeout, connectionsCheckingInterval: Math.min(100, headerTimeout),
        keepAliveTimeout: 10000,
      }, listener);
      // Node otherwise silently truncates headers. Reject the complete raw
      // count explicitly; the native 16 KiB parser bound still applies first.
      server.maxHeadersCount = 0;
      server.maxConnections = 128;
      server.on("checkContinue", () => {});
      const emit = server.emit;
      server.emit = function (event, req, target, ...rest) {
        if (["request", "checkContinue", "upgrade"].includes(event)) {
          const limit = preflight(req);
          if (typeof limit === "number") {
            if (event === "upgrade") target.end(`HTTP/1.1 ${limit} Ingress Denied\r\nConnection: close\r\n\r\n`);
            else {
              target.writeHead(limit, { "Connection": "close" });
              target.end("Request ingress denied");
              target.once("finish", () => req.destroy());
            }
            return true;
          }
          if (event !== "upgrade") {
            let size = 0, denied = false;
            const fail = code => {
              if (denied) return;
              denied = true;
              req.pause(); req.unpipe();
              if (!target.headersSent) {
                target.writeHead(code, { "Connection": "close" });
                target.once("finish", () => req.destroy());
                target.end("Request ingress denied");
              } else req.destroy();
            };
            const timer = setTimeout(() => fail(408), Math.min(bodyTimeout,
              limit.bytes < MAX_BODY ? 10000 : 30000));
            timer.unref();
            for (const name of ["end", "aborted", "close"]) req.once(name, () => clearTimeout(timer));
            // Count only when the maintained consumer starts reading. Adding a
            // data listener here would start flowing before async route lookup
            // finishes and could discard a valid request body before proxying.
            const requestEmit = req.emit;
            req.emit = function (name, ...values) {
              if (name === "data") {
                if (denied) return false;
                size += Buffer.isBuffer(values[0]) ? values[0].length : Buffer.byteLength(values[0]);
                if (size > limit.bytes) { fail(413); return false; }
              }
              return requestEmit.call(this, name, ...values);
            };
          }
          if (event === "checkContinue") {
            target.writeContinue();
            return emit.call(this, "request", req, target, ...rest);
          }
        }
        return emit.call(this, event, req, target, ...rest);
      };
      return server;
    };
  }
}

module.exports = { install, policy };
if (require.main === module) {
  install();
  const cli = fs.realpathSync(process.argv[2]);
  process.argv.splice(1, 1);
  import(pathToFileURL(cli).href).catch(() => process.exit(1));
}
