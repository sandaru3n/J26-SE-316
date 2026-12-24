require("dotenv").config({ quiet: true });

const express = require("express");
const cookieParser = require("cookie-parser");
const cors = require("cors");
const helmet = require("helmet");

const { frontendOrigins, isProduction } = require("./config/env");
const { ping } = require("./config/database");
const analysisController = require("./controllers/analysisController");
const { requireAuth } = require("./middleware/authMiddleware");
const { errorHandler, notFound } = require("./middleware/errorMiddleware");
const adminRoutes = require("./routes/adminRoutes");
const analysisRoutes = require("./routes/analysisRoutes");
const authRoutes = require("./routes/authRoutes");
const codeAuditRoutes = require("./routes/codeAuditRoutes");
const socialVisualRoutes = require("./routes/socialVisualRoutes");
const userRoutes = require("./routes/userRoutes");

const app = express();

app.disable("x-powered-by");
// Behind a reverse proxy in production, so rate limiting sees the real client IP.
if (isProduction) app.set("trust proxy", 1);

app.use(helmet());
// Vite moves to 5174+ when 5173 is busy, so dev also accepts any localhost port.
const DEV_LOCALHOST_ORIGIN = /^http:\/\/(localhost|127\.0\.0\.1):\d+$/;
const allowedOrigins = isProduction ? frontendOrigins : [...frontendOrigins, DEV_LOCALHOST_ORIGIN];

app.use(cors({ origin: allowedOrigins, credentials: true }));
// Social visual results carry the analysis evidence, so that route accepts a larger JSON body.
app.use((req, res, next) => {
  const limit = req.path.startsWith("/api/social-visual") ? "2mb" : "100kb";
  express.json({ limit })(req, res, next);
});
app.use(cookieParser());

app.get("/", (req, res) => {
  res.json({ message: "ScamTrace API Gateway Running", project: "J26-SE-316" });
});

app.get("/api/health", async (req, res) => {
  res.json({ status: "ok", database_connected: await ping() });
});

function healthUrl(base, fallback, path) {
  const root = (base || fallback).replace(/\/+$/, "");
  return root.endsWith(path) ? root : `${root}${path}`;
}

// C1_URL, C2_URL, C3_URL and C4_URL are service base URLs, the same values analysis calls use.
const SERVICE_HEALTH = [
  { id: "c1", url: healthUrl(process.env.C1_URL, "http://127.0.0.1:8001", "/health") },
  { id: "c2", url: healthUrl(process.env.C2_URL, "http://127.0.0.1:8002", "/health") },
  { id: "c3", url: healthUrl(process.env.C3_URL, "http://127.0.0.1:8003", "/health") },
  { id: "c4", url: healthUrl(process.env.C4_URL, "http://127.0.0.1:8000", "/api/v1/health") },
];

async function probeService(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 2500);
  try {
    const response = await fetch(url, { signal: controller.signal });
    return response.ok ? "online" : "offline";
  } catch {
    return "offline";
  } finally {
    clearTimeout(timer);
  }
}

// The dashboard reads this instead of calling component ports from the browser.
app.get("/api/health/services", async (req, res) => {
  const entries = await Promise.all(
    SERVICE_HEALTH.map(async (service) => [service.id, await probeService(service.url)])
  );
  res.json({ services: Object.fromEntries(entries) });
});

app.use("/api/auth", authRoutes);
app.use("/api/users", userRoutes);
app.use("/api/admin", adminRoutes);
app.use("/api/analysis", analysisRoutes);
app.use("/api/social-visual", socialVisualRoutes);
app.use("/api/code-audit", codeAuditRoutes);

// Legacy multi-component endpoint, now authenticated and stored like POST /api/analysis.
app.post("/api/analyze", requireAuth, analysisController.analyze);

app.use(notFound);
app.use(errorHandler);

module.exports = app;
