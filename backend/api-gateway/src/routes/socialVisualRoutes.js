const express = require("express");
const controller = require("../controllers/socialVisualController");
const { requireAuth } = require("../middleware/authMiddleware");

const router = express.Router();

router.get("/results", controller.listResults);
router.get("/results/:resultId", controller.getResult);
router.post("/results", requireAuth, controller.saveResult);

module.exports = router;
