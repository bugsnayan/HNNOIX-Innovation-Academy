/**
 * Client-side behavior for HNNOIX Registration Forms:
 * 1. Automatic age calculation from Date of Birth
 * 2. Automatic fee update for Junior Inventor Class (6-8 vs 9-12)
 * 3. Clear field-level validation before submitting to the server
 */
(function () {
  const form = document.getElementById("registration-form");
  if (!form) return;

  const category = form.dataset.category;
  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  const mobileRegex = /^\d{10}$/;

  // -------------------------------------------------------------------------
  // 1. Automatic Age Calculation from DOB (Junior & College forms)
  // -------------------------------------------------------------------------
  const dobInput = document.getElementById("dob");
  const ageDisplay = document.getElementById("age-display");

  function calculateAge(dobStr) {
    if (!dobStr) return null;
    const dob = new Date(dobStr + "T00:00:00");
    if (Number.isNaN(dob.getTime())) return null;

    const today = new Date();
    const todayDate = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    if (dob >= todayDate) return -1;

    let age = todayDate.getFullYear() - dob.getFullYear();
    const monthDiff = todayDate.getMonth() - dob.getMonth();
    if (monthDiff < 0 || (monthDiff === 0 && todayDate.getDate() < dob.getDate())) {
      age -= 1;
    }
    return age;
  }

  function updateAgeDisplay() {
    if (!dobInput || !ageDisplay) return;
    const val = dobInput.value.trim();
    if (!val) {
      ageDisplay.textContent = "Age will be calculated automatically.";
      return;
    }
    const age = calculateAge(val);
    if (age === null || age < 5 || age > 100) {
      ageDisplay.textContent = "Calculated Age: Invalid date of birth";
    } else {
      ageDisplay.textContent = "Calculated Age: " + age + " years";
    }
  }

  if (dobInput) {
    dobInput.addEventListener("change", updateAgeDisplay);
    dobInput.addEventListener("input", updateAgeDisplay);
    updateAgeDisplay();
  }

  // -------------------------------------------------------------------------
  // 2. Auto-derive Fee from Selected Class (Junior form)
  // -------------------------------------------------------------------------
  const classSelect = document.getElementById("student_class");
  const feeDisplay = document.getElementById("fee-display");

  function updateJuniorFee() {
    if (!classSelect || !feeDisplay) return;
    const rawMap = form.dataset.juniorFees;
    if (!rawMap) return;

    const feeMap = JSON.parse(rawMap);
    const cls = classSelect.value;
    if (!cls) {
      feeDisplay.textContent = "Select class to view fee";
      return;
    }
    const group = ["6", "7", "8"].includes(cls) ? "6-8" : "9-12";
    const info = feeMap[group];
    if (info) {
      feeDisplay.textContent = "₹" + Number(info.fee).toLocaleString("en-IN");
    }
  }

  if (category === "junior" && classSelect) {
    classSelect.addEventListener("change", updateJuniorFee);
    updateJuniorFee();
  }

  // -------------------------------------------------------------------------
  // 3. Client-Side Validation Helpers
  // -------------------------------------------------------------------------
  function setFieldError(fieldName, message) {
    const errorEl = form.querySelector(`[data-error-for="${fieldName}"]`);
    if (errorEl) errorEl.textContent = message;

    const inputEl = document.getElementById(fieldName);
    if (inputEl) inputEl.classList.add("input-invalid");
  }

  function clearErrors() {
    form.querySelectorAll(".field-error").forEach((el) => {
      el.textContent = "";
    });
    form.querySelectorAll(".input-invalid").forEach((el) => {
      el.classList.remove("input-invalid");
    });
  }

  function requireText(fieldName, label, minLen = 1) {
    const el = document.getElementById(fieldName);
    const val = el ? el.value.trim() : "";
    if (!val) {
      setFieldError(fieldName, `${label} is required.`);
      return false;
    }
    if (val.length < minLen) {
      setFieldError(fieldName, `${label} must be at least ${minLen} characters.`);
      return false;
    }
    return true;
  }

  function requireSelect(fieldName, message) {
    const el = document.getElementById(fieldName);
    const val = el ? el.value.trim() : "";
    if (!val) {
      setFieldError(fieldName, message);
      return false;
    }
    return true;
  }

  function validateEmailField(fieldName, label, required = true) {
    const el = document.getElementById(fieldName);
    const val = el ? el.value.trim() : "";
    if (!val) {
      if (required) {
        setFieldError(fieldName, `${label} is required.`);
        return false;
      }
      return true;
    }
    if (!emailRegex.test(val)) {
      setFieldError(fieldName, `Please enter a valid ${label.toLowerCase()}.`);
      return false;
    }
    return true;
  }

  function validateMobileField(fieldName, label) {
    const el = document.getElementById(fieldName);
    const val = el ? el.value.trim() : "";
    if (!val) {
      setFieldError(fieldName, `${label} is required.`);
      return false;
    }
    if (!mobileRegex.test(val)) {
      setFieldError(fieldName, `${label} must be exactly 10 digits.`);
      return false;
    }
    return true;
  }

  function validateDobField() {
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
    return true;
  }

  function validateExperienceField() {
    const el = document.getElementById("years_of_experience");
    const val = el ? el.value.trim() : "";
    if (val === "") {
      setFieldError("years_of_experience", "Years of experience is required.");
      return false;
    }
    const num = Number(val);
    if (Number.isNaN(num) || num < 0 || num > 70) {
      setFieldError("years_of_experience", "Years of experience must be between 0 and 70.");
      return false;
    }
    return true;
  }

  function requireCheckbox(fieldName, message) {
    const el = document.getElementById(fieldName);
    if (!el || !el.checked) {
      setFieldError(fieldName, message);
      return false;
    }
    return true;
  }

  form.addEventListener("submit", function (event) {
    clearErrors();
    let isValid = true;

    if (category === "junior") {
      isValid = requireText("student_full_name", "Student full name", 2) && isValid;
      isValid = validateDobField() && isValid;
      isValid = requireSelect("student_class", "Please select a class (6 to 12).") && isValid;
      isValid = requireText("school_name", "School name") && isValid;
      isValid = requireText("city", "City") && isValid;
      isValid = requireText("state", "State") && isValid;
      isValid = requireText("country", "Country") && isValid;
      isValid = requireText("parent_name", "Parent/guardian name") && isValid;
      isValid = validateEmailField("parent_email", "Parent/guardian email", true) && isValid;
      isValid = validateMobileField("parent_mobile", "Parent/guardian mobile") && isValid;
      isValid = validateEmailField("student_email", "Student email", false) && isValid;
      isValid = requireCheckbox("parent_consent", "Parent/guardian consent is required.") && isValid;
      isValid = requireCheckbox("terms_accepted", "You must acknowledge the Terms and Privacy Policy.") && isValid;
      isValid = requireCheckbox("declaration_accepted", "You must accept the declaration.") && isValid;
    } else if (category === "college") {
      isValid = requireText("full_name", "Full name", 2) && isValid;
      isValid = validateDobField() && isValid;
      isValid = requireText("college_name", "College/University name") && isValid;
      isValid = requireText("course", "Course") && isValid;
      isValid = requireText("branch", "Branch") && isValid;
      isValid = requireSelect("year", "Please select a year (1 to 5).") && isValid;
      isValid = requireText("city", "City") && isValid;
      isValid = requireText("state", "State") && isValid;
      isValid = validateEmailField("email", "Email", true) && isValid;
      isValid = validateMobileField("mobile", "Mobile") && isValid;
      isValid = requireCheckbox("terms_accepted", "You must acknowledge the Terms and Privacy Policy.") && isValid;
      isValid = requireCheckbox("declaration_accepted", "You must accept the declaration.") && isValid;
    } else if (category === "faculty") {
      isValid = requireText("full_name", "Full name", 2) && isValid;
      isValid = requireText("institution", "Institution") && isValid;
      isValid = requireText("department", "Department") && isValid;
      isValid = requireText("designation", "Designation") && isValid;
      isValid = requireText("qualification", "Qualification") && isValid;
      isValid = validateExperienceField() && isValid;
      isValid = requireText("research_areas", "Research areas") && isValid;
      isValid = validateEmailField("email", "Email", true) && isValid;
      isValid = validateMobileField("mobile", "Mobile") && isValid;
      isValid = requireCheckbox("terms_accepted", "You must acknowledge the Terms and Privacy Policy.") && isValid;
      isValid = requireCheckbox("declaration_accepted", "You must accept the declaration.") && isValid;
    } else if (category === "professional") {
      isValid = requireText("full_name", "Full name", 2) && isValid;
      isValid = requireText("organisation", "Organisation") && isValid;
      isValid = requireText("designation", "Designation") && isValid;
      isValid = validateExperienceField() && isValid;
      isValid = requireText("domain_expertise", "Domain expertise") && isValid;
      isValid = validateEmailField("email", "Email", true) && isValid;
      isValid = validateMobileField("mobile", "Mobile") && isValid;
      isValid = requireCheckbox("terms_accepted", "You must acknowledge the Terms and Privacy Policy.") && isValid;
      isValid = requireCheckbox("declaration_accepted", "You must accept the declaration.") && isValid;
    }

    if (!isValid) {
      event.preventDefault();
      const firstInvalid = form.querySelector(".input-invalid, .field-error:not(:empty)");
      if (firstInvalid) {
        firstInvalid.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    }
  });
})();
