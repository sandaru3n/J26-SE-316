const crypto = require("crypto");
const { query } = require("../config/database");
const AppError = require("../utils/AppError");

const MAX_TEXT = 20000;
const MAX_URL = 2000;
const PLATFORMS = new Set([
  "facebook", "instagram", "threads", "x", "tiktok", "whatsapp", "telegram",
  "reddit", "pinterest", "linkedin", "youtube", "other",
]);

function clip(value, max) {
  if (value === undefined || value === null || value === "") return null;
  if (typeof value !== "string") throw new AppError(400, "Text fields must be strings.");
  return value.trim().slice(0, max) || null;
}

/** Drop embedded images and screenshots before the result is stored. */
function stripMedia(value) {
  if (typeof value === "string") return value.startsWith("data:") ? null : value;
  if (Array.isArray(value)) return value.map(stripMedia);
  if (value && typeof value === "object") {
    const cleaned = {};
    for (const [key, item] of Object.entries(value)) cleaned[key] = stripMedia(item);
    return cleaned;
  }
  return value;
}

function riskScore(assessment) {
  const score = Number(assessment?.score);
  if (!Number.isFinite(score)) return null;
  return Math.max(0, Math.min(100, Math.round(score <= 1 ? score * 100 : score)));
}

const SUMMARY_COLUMNS = `r.result_id, r.platform, r.post_text, r.embedded_url, r.source_url,
                         r.risk_level, r.risk_score, r.detected_threat, r.detected_brand, r.conclusion, r.created_at`;

/** POST /api/social-visual/results — store one completed social visual analysis for the signed-in user. */
async function saveResult(req, res) {
  const body = req.body || {};
  const platform = typeof body.platform === "string" ? body.platform.trim().toLowerCase() : "";
  if (!PLATFORMS.has(platform)) throw new AppError(400, "platform is not supported.");
  if (!body.result || typeof body.result !== "object" || Array.isArray(body.result)) {
    throw new AppError(400, "result must be the analysis returned by the social visual analyzer.");
  }

  const assessment = body.result.assessment && typeof body.result.assessment === "object" ? body.result.assessment : {};
  const postText = clip(body.postText ?? body.result?.input?.post_text, MAX_TEXT) || "";
  const record = {
    result_id: `SV-${Date.now()}-${crypto.randomBytes(3).toString("hex").toUpperCase()}`,
    platform,
    post_text: postText,
    embedded_url: clip(body.embeddedUrl ?? body.result?.input?.embedded_url, MAX_URL),
    source_url: clip(body.sourceUrl, MAX_URL),
    risk_level: clip(assessment.level, 20),
    risk_score: riskScore(assessment),
    detected_threat: clip(assessment.detected_threat, 160),
    detected_brand: clip(assessment.detected_brand, 160),
    conclusion: clip(assessment.conclusion, 2000),
    result: stripMedia(body.result),
  };

  await query(
    `INSERT INTO social_visual_results
       (result_id, user_id, platform, post_text, embedded_url, source_url, risk_level, risk_score,
        detected_threat, detected_brand, conclusion, result)
     VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)`,
    [record.result_id, req.user.id, record.platform, record.post_text, record.embedded_url, record.source_url,
     record.risk_level, record.risk_score, record.detected_threat, record.detected_brand, record.conclusion, record.result]
  );
  res.status(201).json({ result: { ...record, created_at: new Date().toISOString() } });
}

/** GET /api/social-visual/results — saved social visual results, visible without signing in. */
async function listResults(req, res) {
  const { rows } = await query(
    `SELECT ${SUMMARY_COLUMNS}
       FROM social_visual_results r
      ORDER BY r.created_at DESC
      LIMIT 200`
  );
  res.json({ results: rows });
}

/** GET /api/social-visual/results/:resultId — one saved result, visible without signing in. */
async function getResult(req, res) {
  const { rows } = await query(
    `SELECT ${SUMMARY_COLUMNS}, r.result
       FROM social_visual_results r
      WHERE r.result_id = $1`,
    [req.params.resultId]
  );
  if (!rows[0]) throw new AppError(404, "Result not found.");
  res.json({ result: rows[0] });
}

module.exports = { saveResult, listResults, getResult };
