// Company details that are the same in every language, in one place for the header, the footer, the
// contact page and the admin footer. The translated ones (slogan, address, working hours) are in
// messages/<locale>/common.json under `site`. These are sample values for the demo shop.
export const siteInfo = {
  name: "Smart Eyewear",
  hotline: "1900 6868",
  // `tel:` form of the hotline (digits only).
  hotlineHref: "tel:19006868",
  email: "hotro@smarteyewear.vn",
  supportEmail: "kythuat@smarteyewear.vn",
  // Card brands only. Checkout also offers bank transfer.
  paymentMethods: ["Visa", "Mastercard", "JCB"],
} as const;
