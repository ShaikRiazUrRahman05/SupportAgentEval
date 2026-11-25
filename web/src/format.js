export const pct = (x, digits = 0) =>
  x === null || x === undefined || Number.isNaN(x) ? "–" : `${(100 * x).toFixed(digits)}%`;

export const INTENT_LABELS = {
  delivery_late_or_missing: "Late or missing delivery",
  delivered_not_received: "Marked delivered, not received",
  wrong_or_damaged_item: "Wrong or damaged item",
  refund_or_return: "Refund or return",
  billing_payment: "Billing or payment",
  account_security: "Account security",
  order_cancel_or_change: "Cancel or change an order",
  prime_membership: "Prime membership",
  device_app_support: "Device or app help",
  courier_conduct: "Courier conduct",
  service_complaint: "Service complaint",
  packaging_or_feedback: "Packaging or feedback",
  praise_thanks: "Praise or thanks",
  promotion_offer: "Promotion or offer",
  content_or_product_availability: "Product or content availability",
  other: "Other / unclear",
};

export const intentLabel = (id) => INTENT_LABELS[id] || (id ? id.replaceAll("_", " ") : "–");

export const REASON_LABELS = {
  legal_or_safety: "legal or safety issue",
  account_security: "account security",
  money_dispute: "money dispute",
  conduct_complaint: "courier conduct",
  repeat_contact: "repeat contact",
  high_anger: "high anger",
  unclear_need: "unclear need",
  low_confidence: "low confidence",
  draft_failed_checks: "draft failed checks",
  llm_error: "model error",
  none: "none",
};

export const reasonLabel = (id) => REASON_LABELS[id] || (id ? id.replaceAll("_", " ") : "–");
