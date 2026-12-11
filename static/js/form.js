/**
 * HNNOIX Multi-Step Registration Wizard:
 * - Step navigation (1: Details -> 2: Interests & Preferences -> 3: Review)
 * - Auto age calculation from DOB + class/category validation
 * - Dynamic Junior fee lookup + live coupon & GST fee summary
 * - Parent mobile OTP send/verify widget
 * - Employer sponsorship GSTIN toggle
 * - Save-and-resume drafts (server + localStorage)
 */
(function () {
  const form = document.getElementById("registration-form");
  if (!form) return;

  const category = form.dataset.category;
  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";
  const gstRate = Number(form.dataset.gstRate || 18);
  const gstTreatment = form.dataset.gstTreatment || "inclusive";
  const collegeIdRequired = form.dataset.collegeIdRequired === "true";

  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  const mobileRegex = /^[6-9]\d{9}$/;
  const gstinRegex = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$/;
  const consumerDomains = new Set(["gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "rediffmail.com"]);

  let currentStep = Number(form.dataset.initialStep || 1);
  let appliedDiscount = 0;
  let appliedCoupon = "";

  // -------------------------------------------------------------------------
  // Step Switching
  // -------------------------------------------------------------------------
  const panels = form.querySelectorAll("[data-step-panel]");
  const indicators = document.querySelectorAll("[data-step-indicator]");

  function goToStep(stepNum) {
    currentStep = stepNum;
    panels.forEach((p) => {
      const active = Number(p.dataset.stepPanel) === stepNum;
      p.hidden = !active;
      p.classList.toggle("is-entering", active);
    });
    indicators.forEach((ind) => {
      const idx = Number(ind.dataset.stepIndicator);
      ind.classList.toggle("is-active", idx === stepNum);
      ind.classList.toggle("is-complete", idx < stepNum);
      if (idx === stepNum) ind.setAttribute("aria-current", "step");
      else ind.removeAttribute("aria-current");
    });
    if (stepNum === 3) {
      populateReview();
      refreshFeeSummary();
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // If server returned errors, open the first panel that contains a server error
  if (form.dataset.hasErrors === "true") {
    for (const panel of panels) {
      const hasErr = Array.from(panel.querySelectorAll(".field-error")).some(
        (el) => el.textContent.trim().length > 0
      );
      if (hasErr) {
        currentStep = Number(panel.dataset.stepPanel);
        break;
      }
    }
  }
  goToStep(currentStep);

  // -------------------------------------------------------------------------
  // Age Calculation & Junior Fee Lookup
  // -------------------------------------------------------------------------
  const dobInput = document.getElementById("dob");
  const ageDisplay = document.getElementById("age-display");
  const classSelect = document.getElementById("student_class");
  const feeDisplay = document.getElementById("fee-display");
  const gstBannerDisplay = document.getElementById("gst-banner-display");

  function calculateAge(dobStr) {
    if (!dobStr) return null;
    const dob = new Date(dobStr + "T00:00:00");
    if (Number.isNaN(dob.getTime())) return null;
    const today = new Date();
    const todayDate = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    if (dob >= todayDate) return -1;
    let age = todayDate.getFullYear() - dob.getFullYear();
    const m = todayDate.getMonth() - dob.getMonth();
    if (m < 0 || (m === 0 && todayDate.getDate() < dob.getDate())) age -= 1;
    return age;
  }

  function updateAgeDisplay() {
    if (!dobInput || !ageDisplay) return;
    const val = dobInput.value.trim();
    if (!val) {
      ageDisplay.textContent = "Age is calculated automatically from DOB.";
      return;
    }
    const age = calculateAge(val);
    ageDisplay.textContent =
      age === null || age < 5 || age > 100
        ? "Calculated Age: Invalid date of birth"
        : "Calculated Age: " + age + " years";
  }

  if (dobInput) {
    dobInput.addEventListener("change", updateAgeDisplay);
    dobInput.addEventListener("input", updateAgeDisplay);
    updateAgeDisplay();
  }

  function getBaseFee() {
    if (category === "junior") {
      const cls = classSelect ? classSelect.value : "";
      if (!cls) return null;
      const feeMap = JSON.parse(form.dataset.juniorFees || "{}");
      const group = ["6", "7", "8"].includes(cls) ? "6-8" : "9-12";
      return feeMap[group] ? Number(feeMap[group].fee) : null;
    }
    return Number(form.dataset.baseFee || 0);
  }

  function refreshFeeSummary() {
    const baseFee = getBaseFee();
    const rTiers = document.getElementById("rail-junior-tiers");
    const rDiscRow = document.getElementById("rail-discount-row");
    if (baseFee === null) {
      if (feeDisplay) feeDisplay.textContent = "₹9,000 – ₹12,000";
      if (gstBannerDisplay) gstBannerDisplay.textContent = "—";
      const rFee = document.getElementById("rail-fee-display");
      const rGst = document.getElementById("rail-gst-display");
      const rTot = document.getElementById("rail-total-display");
      if (rFee) rFee.textContent = "₹9,000 – ₹12,000";
      if (rTiers) rTiers.hidden = false;
      if (rDiscRow) rDiscRow.hidden = true;
      if (rGst) rGst.textContent = "—";
      if (rTot) rTot.textContent = "—";
      return;
    }

    const net = Math.max(0, baseFee - appliedDiscount);
    let gstAmount = 0;
    let total = net;
    if (gstRate > 0) {
      if (gstTreatment === "exclusive") {
        gstAmount = Math.round((net * gstRate) / 100);
        total = net + gstAmount;
      } else {
        gstAmount = Math.round(total - total / (1 + gstRate / 100));
      }
    }

    if (feeDisplay) feeDisplay.textContent = "₹" + baseFee.toLocaleString("en-IN");
    if (gstBannerDisplay) gstBannerDisplay.textContent = "₹" + gstAmount.toLocaleString("en-IN");

    const rFee = document.getElementById("rail-fee-display");
    const rDisc = document.getElementById("rail-discount-display");
    const rGst = document.getElementById("rail-gst-display");
    const rTot = document.getElementById("rail-total-display");
    if (rFee) rFee.textContent = "₹" + baseFee.toLocaleString("en-IN");
    if (rTiers) rTiers.hidden = true;
    if (rDiscRow) rDiscRow.hidden = appliedDiscount <= 0;
    if (rDisc) rDisc.textContent = appliedDiscount > 0 ? "-₹" + appliedDiscount.toLocaleString("en-IN") : "₹0";
    if (rGst) rGst.textContent = "₹" + gstAmount.toLocaleString("en-IN");
    if (rTot) rTot.textContent = "₹" + total.toLocaleString("en-IN");

    const sBase = document.getElementById("summary-base-fee");
    const sDisc = document.getElementById("summary-discount");
    const sGst = document.getElementById("summary-gst");
    const sTot = document.getElementById("summary-total");
    if (sBase) sBase.textContent = "₹" + baseFee.toLocaleString("en-IN");
    if (sDisc) sDisc.textContent = appliedDiscount > 0 ? "-₹" + appliedDiscount.toLocaleString("en-IN") + " (" + appliedCoupon + ")" : "₹0";
    if (sGst) sGst.textContent = "₹" + gstAmount.toLocaleString("en-IN");
    if (sTot) sTot.textContent = "₹" + total.toLocaleString("en-IN");
  }

  if (classSelect) {
    classSelect.addEventListener("change", refreshFeeSummary);
  }
  refreshFeeSummary();

  // -------------------------------------------------------------------------
  // Employer Sponsorship Toggle (Professional)
  // -------------------------------------------------------------------------
  const sponsorToggle = document.getElementById("employer_sponsoring");
  const sponsorBox = document.getElementById("sponsor-fields-box");
  if (sponsorToggle && sponsorBox) {
    sponsorToggle.addEventListener("change", () => {
      sponsorBox.hidden = !sponsorToggle.checked;
    });
  }

  // -------------------------------------------------------------------------
  // Same as Mobile -> WhatsApp helper
  // -------------------------------------------------------------------------
  const copyWhatsappBtn = document.getElementById("copy-mobile-whatsapp-btn");
  if (copyWhatsappBtn) {
    copyWhatsappBtn.addEventListener("click", () => {
      const sourceEl = document.getElementById(category === "junior" ? "parent_mobile" : "mobile");
      const targetEl = document.getElementById("whatsapp_number");
      if (sourceEl && targetEl) targetEl.value = sourceEl.value.trim();
    });
  }

  // -------------------------------------------------------------------------
  // Junior Parent Mobile OTP
  // -------------------------------------------------------------------------
  const sendOtpBtn = document.getElementById("send-parent-otp-btn");
  const verifyOtpBtn = document.getElementById("verify-parent-otp-btn");
  const otpRow = document.getElementById("parent-otp-verify-row");
  const otpStatus = document.getElementById("parent-otp-status");

  if (sendOtpBtn) {
    sendOtpBtn.addEventListener("click", async () => {
      const mobileEl = document.getElementById("parent_mobile");
      const mobile = mobileEl ? mobileEl.value.trim() : "";
      clearFieldError("parent_mobile");
      if (!mobileRegex.test(mobile)) {
        setFieldError("parent_mobile", "Enter a valid 10-digit Indian mobile number before requesting OTP.");
        return;
      }
      const res = await fetch("/api/otp/send", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
        body: JSON.stringify({ mobile }),
      });
      const data = await res.json();
      if (!res.ok) {
        setFieldError("parent_mobile", data.error || "Unable to send OTP.");
        return;
      }
      otpRow.hidden = false;
      otpStatus.textContent = data.sandbox_code
        ? "OTP sent (Sandbox OTP: " + data.sandbox_code + ")."
        : "6-digit OTP sent to " + mobile + ".";
    });
  }

  if (verifyOtpBtn) {
    verifyOtpBtn.addEventListener("click", async () => {
      const mobile = document.getElementById("parent_mobile").value.trim();
      const code = document.getElementById("parent_otp_code").value.trim();
      const res = await fetch("/api/otp/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
        body: JSON.stringify({ mobile, code }),
      });
      const data = await res.json();
      if (!res.ok) {
        setFieldError("parent_mobile", data.message || "Incorrect OTP.");
        return;
      }
      clearFieldError("parent_mobile");
      otpStatus.textContent = "Parent mobile verified.";
    });
  }

  // -------------------------------------------------------------------------
  // Coupon Validation
  // -------------------------------------------------------------------------
  const applyCouponBtn = document.getElementById("apply-coupon-btn");
  const couponFeedback = document.getElementById("coupon-feedback");
  if (applyCouponBtn) {
    applyCouponBtn.addEventListener("click", async () => {
      const code = document.getElementById("coupon_code").value.trim();
      clearFieldError("coupon_code");
      if (!code) {
        appliedDiscount = 0;
        appliedCoupon = "";
        if (couponFeedback) couponFeedback.textContent = "";
        refreshFeeSummary();
        return;
      }
      const res = await fetch("/api/coupons/validate", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
        body: JSON.stringify({
          category,
          student_class: classSelect ? classSelect.value : null,
          coupon_code: code,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        appliedDiscount = 0;
        appliedCoupon = "";
        setFieldError("coupon_code", data.coupon_error || data.error || "Invalid coupon.");
        if (couponFeedback) couponFeedback.textContent = "";
      } else {
        appliedDiscount = Number(data.discount_amount || 0);
        appliedCoupon = data.coupon_code || code.toUpperCase();
        if (couponFeedback) {
          couponFeedback.textContent = `Coupon ${appliedCoupon} applied (-₹${appliedDiscount.toLocaleString("en-IN")}).`;
        }
      }
      refreshFeeSummary();
    });
  }

  // -------------------------------------------------------------------------
  // Save & Resume Draft
  // -------------------------------------------------------------------------
  function collectFormFieldsObject() {
    const fd = new FormData(form);
    const obj = {};
    for (const [k, v] of fd.entries()) {
      if (k === "csrf_token" || k === "id_card_file") continue;
      if (k === "technology_interests") {
        obj[k] = obj[k] || [];
        obj[k].push(v);
      } else {
        obj[k] = v;
      }
    }
    return obj;
  }

  document.querySelectorAll(".save-draft-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const payload = {
        category,
        draft_token: document.getElementById("draft_token").value,
        current_step: currentStep,
        fields: collectFormFieldsObject(),
      };
      const res = await fetch("/api/drafts/save", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (res.ok) {
        document.getElementById("draft_token").value = data.draft_token;
        const banner = document.getElementById("draft-status-banner");
        banner.innerHTML =
          'Draft saved. Bookmark or copy your resume link: <a href="' +
          data.resume_url +
          '">' +
          data.resume_url +
          "</a>";
        banner.hidden = false;
        banner.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    });
  });

  // -------------------------------------------------------------------------
  // Per-Step Validation Helpers
  // -------------------------------------------------------------------------
  function setFieldError(fieldName, message) {
    const errorEl = form.querySelector(`[data-error-for="${fieldName}"]`);
    if (errorEl) errorEl.textContent = message;
    const inputEl = document.getElementById(fieldName);
    if (inputEl) inputEl.classList.add("input-invalid");
  }

  function clearFieldError(fieldName) {
    const errorEl = form.querySelector(`[data-error-for="${fieldName}"]`);
    if (errorEl) errorEl.textContent = "";
    const inputEl = document.getElementById(fieldName);
    if (inputEl) inputEl.classList.remove("input-invalid");
  }

  function clearPanelErrors(stepNum) {
    const panel = form.querySelector(`[data-step-panel="${stepNum}"]`);
    if (!panel) return;
    panel.querySelectorAll(".field-error").forEach((el) => (el.textContent = ""));
    panel.querySelectorAll(".input-invalid").forEach((el) => el.classList.remove("input-invalid"));
  }

  function requireText(id, label, minLen = 1) {
    const el = document.getElementById(id);
    const val = el ? el.value.trim() : "";
    if (!val) {
      setFieldError(id, `${label} is required.`);
      return false;
    }
    if (val.length < minLen) {
      setFieldError(id, `${label} must be at least ${minLen} characters.`);
      return false;
    }
    return true;
  }

  function requireSelect(id, msg) {
    const el = document.getElementById(id);
    if (!el || !el.value.trim()) {
      setFieldError(id, msg);
      return false;
    }
    return true;
  }

  function checkEmail(id, label, required = true) {
    const el = document.getElementById(id);
    const val = el ? el.value.trim() : "";
    if (!val) {
      if (required) {
        setFieldError(id, `${label} is required.`);
        return false;
      }
      return true;
    }
    if (!emailRegex.test(val)) {
      setFieldError(id, `Please enter a valid ${label.toLowerCase()}.`);
      return false;
    }
    return true;
  }

  function checkMobile(id, label) {
    const el = document.getElementById(id);
    const val = el ? el.value.trim() : "";
    if (!val) {
      setFieldError(id, `${label} is required.`);
      return false;
    }
    if (!mobileRegex.test(val)) {
      setFieldError(id, `${label} must be a valid 10-digit Indian mobile number (starting with 6–9).`);
      return false;
    }
    return true;
  }

  function checkDob() {
    const el = document.getElementById("dob");
    const val = el ? el.value.trim() : "";
    if (!val) {
      setFieldError("dob", "Date of birth is required.");
      return false;
    }
    const age = calculateAge(val);
    if (age === null || age < 5 || age > 100) {
      setFieldError("dob", "Please enter a valid date of birth in the past.");
      return false;
    }
    if (category === "junior") {
      const cls = classSelect ? Number(classSelect.value) : 0;
      if (cls >= 6 && cls <= 12) {
        const minAge = cls + 3;
        const maxAge = Math.min(20, cls + 9);
        if (age < minAge || age > maxAge) {
          setFieldError("dob", `Date of birth (age ${age}) is inconsistent with Class ${cls} (expected age ${minAge}–${maxAge}).`);
          return false;
        }
      }
    } else if (category === "college" && (age < 15 || age > 60)) {
      setFieldError("dob", `Date of birth (age ${age}) is inconsistent with College Student category (expected age 15–60).`);
      return false;
    }
    return true;
  }

  function checkExperience() {
    const el = document.getElementById("years_of_experience");
    const val = el ? el.value.trim() : "";
    if (val === "") {
      setFieldError("years_of_experience", "Years of experience is required.");
      return false;
    }
    const n = Number(val);
    if (Number.isNaN(n) || n < 0 || n > 70) {
      setFieldError("years_of_experience", "Years of experience must be between 0 and 70.");
      return false;
    }
    return true;
  }

  function requireCheckbox(id, msg) {
    const el = document.getElementById(id);
    if (!el || !el.checked) {
      setFieldError(id, msg);
      return false;
    }
    return true;
  }

  function validateStep1() {
    clearPanelErrors(1);
    let ok = true;
    if (category === "junior") {
      ok = requireText("student_full_name", "Student full name", 2) && ok;
      ok = checkDob() && ok;
      ok = requireSelect("student_class", "Please select a class (6 to 12).") && ok;
      ok = requireText("school_name", "School name") && ok;
      ok = requireText("city", "City") && ok;
      ok = requireText("state", "State") && ok;
      ok = requireText("country", "Country") && ok;
      ok = checkEmail("student_email", "Student email", false) && ok;
      ok = requireText("parent_name", "Parent/guardian name") && ok;
      ok = requireSelect("guardian_relationship", "Please select relationship.") && ok;
      ok = checkEmail("parent_email", "Parent/guardian email", true) && ok;
      ok = checkMobile("emergency_contact", "Emergency contact") && ok;
      ok = checkMobile("parent_mobile", "Parent/guardian mobile") && ok;
    } else if (category === "college") {
      ok = requireText("full_name", "Full name", 2) && ok;
      ok = checkDob() && ok;
      ok = requireText("college_name", "College/University name") && ok;
      ok = requireText("enrolment_number", "College enrolment / ID number", 3) && ok;
      ok = requireText("course", "Course") && ok;
      ok = requireText("branch", "Branch") && ok;
      ok = requireSelect("year", "Please select a year (1 to 5).") && ok;
      ok = requireSelect("expected_graduation_year", "Please select expected graduation year.") && ok;
      ok = requireText("city", "City") && ok;
      ok = requireText("state", "State") && ok;
      ok = checkEmail("email", "Email", true) && ok;
      ok = checkMobile("mobile", "Mobile") && ok;
      const idFile = document.getElementById("id_card_file");
      if (collegeIdRequired && (!idFile || !idFile.files || idFile.files.length === 0)) {
        setFieldError("id_card_file", "College ID card upload is required.");
        ok = false;
      }
    } else if (category === "faculty") {
      ok = requireText("full_name", "Full name", 2) && ok;
      ok = requireText("institution", "Institution") && ok;
      ok = requireText("department", "Department") && ok;
      ok = requireText("designation", "Designation") && ok;
      ok = requireText("qualification", "Qualification") && ok;
      ok = checkExperience() && ok;
      ok = requireText("research_areas", "Research areas") && ok;
      ok = checkEmail("email", "Email", true) && ok;
      ok = checkMobile("mobile", "Mobile") && ok;
      const empId = document.getElementById("employee_id").value.trim();
      const emailVal = document.getElementById("email").value.trim().toLowerCase();
      const domain = emailVal.includes("@") ? emailVal.split("@").pop() : "";
      if (!empId && consumerDomains.has(domain)) {
        setFieldError("employee_id", "Provide your Employee ID when using a personal email address.");
        ok = false;
      }
    } else if (category === "professional") {
      ok = requireText("full_name", "Full name", 2) && ok;
      ok = requireText("organisation", "Organisation") && ok;
      ok = requireText("designation", "Designation") && ok;
      ok = requireSelect("industry_sector", "Please select your industry sector.") && ok;
      ok = checkExperience() && ok;
      ok = requireText("domain_expertise", "Domain expertise") && ok;
      ok = checkEmail("email", "Email", true) && ok;
      ok = checkMobile("mobile", "Mobile") && ok;
      const linkedin = document.getElementById("linkedin_url").value.trim();
      if (linkedin && !linkedin.startsWith("http://") && !linkedin.startsWith("https://")) {
        setFieldError("linkedin_url", "LinkedIn URL must start with http:// or https://.");
        ok = false;
      }
      if (sponsorToggle && sponsorToggle.checked) {
        ok = requireText("sponsor_company_name", "Sponsoring company name") && ok;
        const gstinEl = document.getElementById("sponsor_gstin");
        const gstinVal = gstinEl ? gstinEl.value.trim().toUpperCase() : "";
        if (!gstinRegex.test(gstinVal)) {
          setFieldError("sponsor_gstin", "Enter a valid 15-character GSTIN.");
          ok = false;
        }
        ok = requireText("sponsor_billing_contact", "Billing contact") && ok;
      }
    }
    return ok;
  }

  function validateStep2() {
    clearPanelErrors(2);
    let ok = true;
    ok = checkMobile("whatsapp_number", "WhatsApp number") && ok;
    ok = requireSelect("preferred_batch_mode", "Please select a preferred batch / mode.") && ok;
    ok = requireSelect("referral_source", "Please select how you heard about HNNOIX.") && ok;
    return ok;
  }

  function validateStep3() {
    clearPanelErrors(3);
    let ok = true;
    if (category === "junior") {
      ok = requireCheckbox("parent_consent", "Parent/guardian consent is required.") && ok;
    }
    ok = requireCheckbox("terms_accepted", "You must acknowledge the Terms and Privacy Policy.") && ok;
    ok = requireCheckbox("refund_policy_accepted", "You must acknowledge the Refund Policy.") && ok;
    ok = requireCheckbox("declaration_accepted", "You must accept the declaration.") && ok;
    return ok;
  }

  // -------------------------------------------------------------------------
  // Populate Step 3 Review
  // -------------------------------------------------------------------------
  function addReviewRows(container, rows) {
    container.innerHTML = "";
    rows.forEach(([label, val]) => {
      const row = document.createElement("div");
      row.className = "summary-row";
      const lbl = document.createElement("span");
      lbl.textContent = label;
      const strong = document.createElement("strong");
      strong.textContent = val || "—";
      row.appendChild(lbl);
      row.appendChild(strong);
      container.appendChild(row);
    });
  }

  function valOf(id) {
    const el = document.getElementById(id);
    return el ? el.value.trim() : "";
  }

  function populateReview() {
    const step1Body = document.getElementById("review-step1-body");
    const step2Body = document.getElementById("review-step2-body");

    if (category === "junior") {
      addReviewRows(step1Body, [
        ["Student Name", valOf("student_full_name")],
        ["Date of Birth", valOf("dob")],
        ["Class", "Class " + valOf("student_class")],
        ["School", valOf("school_name")],
        ["Location", `${valOf("city")}, ${valOf("state")}, ${valOf("country")}`],
        ["Parent / Guardian", `${valOf("parent_name")} (${valOf("guardian_relationship")})`],
        ["Parent Email", valOf("parent_email")],
        ["Parent Mobile", valOf("parent_mobile")],
        ["Emergency Contact", valOf("emergency_contact")],
        ["Student Email", valOf("student_email") || "—"],
      ]);
    } else if (category === "college") {
      addReviewRows(step1Body, [
        ["Full Name", valOf("full_name")],
        ["Date of Birth", valOf("dob")],
        ["College / University", valOf("college_name")],
        ["Enrolment / ID Number", valOf("enrolment_number")],
        ["Course & Branch", `${valOf("course")} – ${valOf("branch")}`],
        ["Year / Graduation", `Year ${valOf("year")} (Grad ${valOf("expected_graduation_year")})`],
        ["Location", `${valOf("city")}, ${valOf("state")}`],
        ["Email / Mobile", `${valOf("email")} / ${valOf("mobile")}`],
      ]);
    } else if (category === "faculty") {
      addReviewRows(step1Body, [
        ["Full Name", valOf("full_name")],
        ["Institution", valOf("institution")],
        ["Department & Designation", `${valOf("department")} – ${valOf("designation")}`],
        ["Qualification", valOf("qualification")],
        ["Experience", `${valOf("years_of_experience")} years`],
        ["Employee ID", valOf("employee_id") || "Institutional email used"],
        ["ORCID / Publications", valOf("orcid_or_publications") || "—"],
        ["Research Areas", valOf("research_areas")],
        ["Email / Mobile", `${valOf("email")} / ${valOf("mobile")}`],
      ]);
    } else {
      const rows = [
        ["Full Name", valOf("full_name")],
        ["Organisation & Role", `${valOf("organisation")} – ${valOf("designation")}`],
        ["Industry Sector", valOf("industry_sector")],
        ["Experience", `${valOf("years_of_experience")} years`],
        ["Domain Expertise", valOf("domain_expertise")],
        ["LinkedIn", valOf("linkedin_url") || "—"],
        ["Email / Mobile", `${valOf("email")} / ${valOf("mobile")}`],
      ];
      if (sponsorToggle && sponsorToggle.checked) {
        rows.push(["Sponsor Company", `${valOf("sponsor_company_name")} (GSTIN: ${valOf("sponsor_gstin").toUpperCase()})`]);
        rows.push(["Billing Contact", valOf("sponsor_billing_contact")]);
      }
      addReviewRows(step1Body, rows);
    }

    const interests = Array.from(
      form.querySelectorAll('input[name="technology_interests"]:checked')
    ).map((el) => el.value);
    addReviewRows(step2Body, [
      ["Technology Interests", interests.length ? interests.join(", ") : "None selected"],
      ["WhatsApp Number", valOf("whatsapp_number")],
      ["Preferred Batch / Mode", valOf("preferred_batch_mode")],
      ["Referral Source", valOf("referral_source")],
      ["Coupon Code", valOf("coupon_code").toUpperCase() || "None"],
    ]);
  }

  // -------------------------------------------------------------------------
  // Navigation & Submit Handlers
  // -------------------------------------------------------------------------
  form.querySelectorAll(".next-step-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextStep = Number(btn.dataset.next);
      const valid = currentStep === 1 ? validateStep1() : validateStep2();
      if (valid) goToStep(nextStep);
    });
  });

  form.querySelectorAll(".prev-step-btn").forEach((btn) => {
    btn.addEventListener("click", () => goToStep(Number(btn.dataset.prev)));
  });

  form.querySelectorAll(".jump-step-btn").forEach((btn) => {
    btn.addEventListener("click", () => goToStep(Number(btn.dataset.jump)));
  });

  form.addEventListener("submit", (event) => {
    if (!validateStep1()) {
      event.preventDefault();
      goToStep(1);
      return;
    }
    if (!validateStep2()) {
      event.preventDefault();
      goToStep(2);
      return;
    }
    if (!validateStep3()) {
      event.preventDefault();
      goToStep(3);
    }
  });

  // Warn user on "Not your category? Switch" if any non-default inputs exist
  let isFormDirty = false;
  form.addEventListener("input", () => {
    isFormDirty = true;
  });
  form.addEventListener("change", () => {
    isFormDirty = true;
  });

  const switchLink = document.getElementById("switch-category-link");
  const leaveDialog = document.getElementById("leave-confirm-dialog");
  const leaveStayBtn = document.getElementById("leave-stay-btn");

  function closeLeaveDialog() {
    if (!leaveDialog) return;
    leaveDialog.hidden = true;
    if (switchLink) switchLink.focus();
  }

  if (switchLink) {
    switchLink.addEventListener("click", (event) => {
      if (isFormDirty && leaveDialog) {
        event.preventDefault();
        leaveDialog.hidden = false;
        if (leaveStayBtn) leaveStayBtn.focus();
      }
    });
  }
  if (leaveStayBtn) {
    leaveStayBtn.addEventListener("click", closeLeaveDialog);
  }
  if (leaveDialog) {
    leaveDialog.addEventListener("click", (event) => {
      if (event.target === leaveDialog) closeLeaveDialog();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !leaveDialog.hidden) {
        closeLeaveDialog();
      }
    });
  }
})();
