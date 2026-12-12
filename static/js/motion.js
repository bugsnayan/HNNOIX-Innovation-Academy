/* ==========================================================================
   HNNOIX Shared Motion Controller (Vanilla JS, Zero External Dependencies)
   Loaded ONLY on /, /about, /about-ceo, and /awards.
   ========================================================================== */
(function () {
  "use strict";

  var reduceQuery = window.matchMedia
    ? window.matchMedia("(prefers-reduced-motion: reduce)")
    : null;
  var prefersReducedMotion = Boolean(reduceQuery && reduceQuery.matches);

  /* ------------------------------------------------------------------------
     1. Scroll Progress Bar + Subtle Hero Parallax (<= 20px, Desktop only)
     ------------------------------------------------------------------------ */
  var progressBar = document.getElementById("scroll-progress-bar");
  var parallaxNodes = Array.prototype.slice.call(
    document.querySelectorAll("[data-parallax-hero]")
  );
  var ticking = false;

  function updateScrollEffects() {
    ticking = false;
    var doc = document.documentElement;
    var scrollTop = window.scrollY || doc.scrollTop || 0;

    if (progressBar) {
      var scrollable = Math.max(1, doc.scrollHeight - window.innerHeight);
      var ratio = Math.min(1, Math.max(0, scrollTop / scrollable));
      progressBar.style.transform = "scaleX(" + ratio.toFixed(4) + ")";
    }

    if (!prefersReducedMotion && parallaxNodes.length && window.innerWidth >= 960) {
      var offset = Math.min(20, Math.round(scrollTop * 0.08));
      parallaxNodes.forEach(function (el) {
        el.style.setProperty("--parallax-y", offset + "px");
      });
    } else if (parallaxNodes.length) {
      parallaxNodes.forEach(function (el) {
        el.style.setProperty("--parallax-y", "0px");
      });
    }
  }

  if (progressBar || parallaxNodes.length) {
    window.addEventListener(
      "scroll",
      function () {
        if (!ticking) {
          ticking = true;
          window.requestAnimationFrame(updateScrollEffects);
        }
      },
      { passive: true }
    );
    updateScrollEffects();
  }

  /* ------------------------------------------------------------------------
     2. Ease-Out Counters (1.5s once on scroll; immediate on reduced motion)
     ------------------------------------------------------------------------ */
  function formatNumber(n, separator) {
    if (!separator) return String(n);
    return n.toLocaleString("en-IN");
  }

  function animateCounter(el) {
    if (el.getAttribute("data-counted") === "true") return;
    el.setAttribute("data-counted", "true");

    var target = parseInt(el.getAttribute("data-count-to") || "0", 10);
    var suffix = el.getAttribute("data-count-suffix") || "";
    var useSep = el.getAttribute("data-count-sep") === "true";

    if (prefersReducedMotion || isNaN(target) || target <= 0) {
      el.textContent = formatNumber(target, useSep) + suffix;
      return;
    }

    var duration = 1500;
    var start = null;
    function step(ts) {
      if (!start) start = ts;
      var elapsed = Math.min(1, (ts - start) / duration);
      var eased = 1 - Math.pow(1 - elapsed, 3);
      var val = Math.round(target * eased);
      el.textContent = formatNumber(val, useSep) + suffix;
      if (elapsed < 1) {
        window.requestAnimationFrame(step);
      } else {
        el.textContent = formatNumber(target, useSep) + suffix;
      }
    }
    window.requestAnimationFrame(step);
  }

  /* ------------------------------------------------------------------------
     3. IntersectionObserver (Threshold 0.15, Once Only)
     ------------------------------------------------------------------------ */
  var revealSelector =
    ".reveal-up, .reveal-left, .reveal-right, .reveal-scale, .reveal-fade, .section-underline, [data-step-flow], .career-timeline";
  var revealEls = Array.prototype.slice.call(
    document.querySelectorAll(revealSelector)
  );
  var counterEls = Array.prototype.slice.call(
    document.querySelectorAll("[data-count-to]")
  );

  function showImmediately(el) {
    el.classList.add("is-visible");
  }

  if (prefersReducedMotion || typeof window.IntersectionObserver !== "function") {
    revealEls.forEach(showImmediately);
    counterEls.forEach(animateCounter);
  } else {
    var observer = new IntersectionObserver(
      function (entries, obs) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          var target = entry.target;
          if (target.hasAttribute("data-count-to")) {
            animateCounter(target);
          } else {
            showImmediately(target);
          }
          obs.unobserve(target);
        });
      },
      { threshold: 0.15, rootMargin: "0px 0px -20px 0px" }
    );

    revealEls.forEach(function (el) {
      observer.observe(el);
    });
    counterEls.forEach(function (el) {
      observer.observe(el);
    });
  }

  /* ------------------------------------------------------------------------
     4. Home Hero Background Video (Automatic, Decorative, Env-Guarded)
     ------------------------------------------------------------------------ */
  var heroSection = document.getElementById("home-hero-band");
  var heroVideo = document.getElementById("hero-bg-video");

  if (heroSection && heroVideo) {
    var conn =
      navigator.connection ||
      navigator.mozConnection ||
      navigator.webkitConnection ||
      null;
    var saveData = Boolean(conn && conn.saveData);
    var slowConn = Boolean(
      conn &&
        (conn.effectiveType === "slow-2g" ||
          conn.effectiveType === "2g" ||
          conn.effectiveType === "3g")
    );

    if (prefersReducedMotion || saveData || slowConn) {
      heroVideo.removeAttribute("autoplay");
      heroVideo.pause();
    } else {
      heroVideo.muted = true;
      heroVideo.defaultMuted = true;
      heroVideo.playsInline = true;
      heroVideo.loop = true;

      var videoLoaded = false;
      function loadVideoIfNeeded() {
        if (videoLoaded) return;
        videoLoaded = true;
        var sources = heroVideo.querySelectorAll("source[data-src]");
        sources.forEach(function (srcEl) {
          srcEl.setAttribute("src", srcEl.getAttribute("data-src"));
        });
        if (sources.length) {
          heroVideo.load();
        }
      }

      function markVideoReady() {
        heroVideo.classList.add("is-ready");
      }

      heroVideo.addEventListener("canplay", function () {
        markVideoReady();
        attemptPlay();
      });
      heroVideo.addEventListener("playing", markVideoReady);

      function attemptPlay() {
        if (document.hidden) return;
        loadVideoIfNeeded();
        if (heroVideo.readyState >= 2) markVideoReady();
        var playPromise = heroVideo.play();
        if (playPromise && typeof playPromise.catch === "function") {
          playPromise.catch(function () {});
        }
      }

      attemptPlay();
      window.addEventListener("pointerdown", attemptPlay, { once: true, passive: true });
      window.addEventListener("keydown", attemptPlay, { once: true, passive: true });

      document.addEventListener("visibilitychange", function () {
        if (document.hidden) {
          heroVideo.pause();
        } else {
          attemptPlay();
        }
      });

      if (typeof window.IntersectionObserver === "function") {
        var heroObs = new IntersectionObserver(
          function (entries) {
            entries.forEach(function (entry) {
              if (!entry.isIntersecting) {
                heroVideo.pause();
              } else if (!document.hidden) {
                attemptPlay();
              }
            });
          },
          { threshold: 0.08 }
        );
        heroObs.observe(heroSection);
      }
    }
  }

  /* ------------------------------------------------------------------------
     5. Rotating CEO Roles (Inventor / Standards Contributor / Founder)
     ------------------------------------------------------------------------ */
  var roleNode = document.querySelector("[data-role-rotator]");
  if (roleNode && !prefersReducedMotion) {
    var rolesRaw = roleNode.getAttribute("data-roles") || "";
    var roles = rolesRaw
      .split("|")
      .map(function (r) {
        return r.trim();
      })
      .filter(Boolean);
    if (roles.length > 1) {
      var roleIdx = 0;
      window.setInterval(function () {
        roleNode.classList.add("is-fading");
        window.setTimeout(function () {
          roleIdx = (roleIdx + 1) % roles.length;
          roleNode.textContent = roles[roleIdx];
          roleNode.classList.remove("is-fading");
        }, 220);
      }, 3000);
    }
  }

  /* ------------------------------------------------------------------------
     6. Reusable Auto-Scrolling Marquee + Shared Accessible Lightbox
     ------------------------------------------------------------------------ */
  var lightbox = document.getElementById("portal-lightbox");
  var lbImg = document.getElementById("portal-lightbox-img");
  var lbCap = document.getElementById("portal-lightbox-caption");
  var lbCounter = document.getElementById("portal-lightbox-counter");
  var lbClose = document.getElementById("portal-lightbox-close");
  var lbPrev = document.getElementById("portal-lightbox-prev");
  var lbNext = document.getElementById("portal-lightbox-next");

  var activeGroupSlides = [];
  var activeSlideIdx = 0;
  var lastTriggerEl = null;

  function renderLightboxSlide(idx) {
    if (!activeGroupSlides.length || !lightbox) return;
    activeSlideIdx = (idx + activeGroupSlides.length) % activeGroupSlides.length;
    var item = activeGroupSlides[activeSlideIdx];
    lbImg.src = item.src;
    lbImg.alt = item.alt || "Photograph preview";
    lbCap.textContent = item.caption || "";
    lbCap.hidden = !item.caption;
    lbCounter.textContent = activeSlideIdx + 1 + " / " + activeGroupSlides.length;
  }

  function openPortalLightbox(slides, idx, trigger) {
    if (!lightbox || !slides.length) return;
    activeGroupSlides = slides;
    lastTriggerEl = trigger;
    renderLightboxSlide(idx);
    lightbox.hidden = false;
    lbClose.focus();
  }

  function closePortalLightbox() {
    if (!lightbox || lightbox.hidden) return;
    lightbox.hidden = true;
    if (lastTriggerEl && typeof lastTriggerEl.focus === "function") {
      lastTriggerEl.focus();
    }
  }

  if (lightbox) {
    lbClose.addEventListener("click", closePortalLightbox);
    lbPrev.addEventListener("click", function () {
      renderLightboxSlide(activeSlideIdx - 1);
    });
    lbNext.addEventListener("click", function () {
      renderLightboxSlide(activeSlideIdx + 1);
    });
    lightbox.addEventListener("click", function (e) {
      if (e.target === lightbox) closePortalLightbox();
    });
    document.addEventListener("keydown", function (e) {
      if (lightbox.hidden) return;
      if (e.key === "Escape") {
        e.preventDefault();
        closePortalLightbox();
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        renderLightboxSlide(activeSlideIdx - 1);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        renderLightboxSlide(activeSlideIdx + 1);
      }
    });
  }

  // Expose helper cleanly so gallery grids can also use shared lightbox
  window.hnnoixOpenLightbox = openPortalLightbox;

  var marquees = Array.prototype.slice.call(
    document.querySelectorAll("[data-marquee]")
  );
  marquees.forEach(function (section) {
    var viewport = section.querySelector(".marquee-viewport");
    var primaryCards = Array.prototype.slice.call(
      section.querySelectorAll(".marquee-card[data-lightbox-src]")
    );

    var slides = primaryCards.map(function (c) {
      return {
        src: c.getAttribute("data-lightbox-src"),
        alt: c.getAttribute("data-lightbox-alt") || "",
        caption: c.getAttribute("data-lightbox-caption") || "",
      };
    });

    primaryCards.forEach(function (card, idx) {
      card.addEventListener("click", function () {
        openPortalLightbox(slides, idx, card);
      });
    });

    if (prefersReducedMotion) {
      section.classList.add("is-paused");
    }

      if (viewport) {
      viewport.addEventListener(
        "touchstart",
        function () {
          section.classList.add("is-paused");
        },
        { passive: true }
      );
      viewport.addEventListener(
        "touchend",
        function () {
          if (!prefersReducedMotion) {
            window.setTimeout(function () {
              section.classList.remove("is-paused");
            }, 1800);
          }
        },
        { passive: true }
      );
    }
  });

  /* ------------------------------------------------------------------------
     7. 3D Pointer Card Tilt, Portrait Depth, Stat Flips & Scroll Rail
     ------------------------------------------------------------------------ */
  var statFlipCards = Array.prototype.slice.call(
    document.querySelectorAll("[data-stat-flip]")
  );
  statFlipCards.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var next = !btn.classList.contains("is-flipped");
      btn.classList.toggle("is-flipped", next);
      btn.setAttribute("aria-pressed", next ? "true" : "false");
    });
  });

  var finePointer = window.matchMedia
    ? window.matchMedia("(hover: hover) and (pointer: fine)").matches
    : false;

  if (finePointer && !prefersReducedMotion) {
    var tiltTargets = Array.prototype.slice.call(
      document.querySelectorAll(".inst-card, .credential-card, .event-card, [data-portrait-stage]")
    );
    tiltTargets.forEach(function (card) {
      var maxDeg = card.hasAttribute("data-portrait-stage") ? 5 : 6;
      card.addEventListener("mousemove", function (e) {
        var r = card.getBoundingClientRect();
        if (!r.width || !r.height) return;
        var px = (e.clientX - r.left) / r.width;
        var py = (e.clientY - r.top) / r.height;
        var ry = ((px - 0.5) * 2 * maxDeg).toFixed(2) + "deg";
        var rx = ((0.5 - py) * 2 * maxDeg).toFixed(2) + "deg";
        card.style.setProperty("--tilt-rx", rx);
        card.style.setProperty("--tilt-ry", ry);
        card.style.setProperty("--tilt-gx", (px * 100).toFixed(1) + "%");
        card.style.setProperty("--tilt-gy", (py * 100).toFixed(1) + "%");
        card.classList.add("is-tilting");
      });
      card.addEventListener("mouseleave", function () {
        card.classList.remove("is-tilting");
        card.style.removeProperty("--tilt-rx");
        card.style.removeProperty("--tilt-ry");
      });
    });
  }

  var timelineEl = document.querySelector(".career-timeline");
  if (timelineEl) {
    if (prefersReducedMotion) {
      timelineEl.style.setProperty("--rail-progress", "1");
    } else {
      function updateTimelineRail() {
        var r = timelineEl.getBoundingClientRect();
        var vh = window.innerHeight || 800;
        var pct = (vh * 0.72 - r.top) / Math.max(1, r.height);
        var clamped = Math.min(1, Math.max(0.08, pct));
        timelineEl.style.setProperty("--rail-progress", clamped.toFixed(3));
      }
      window.addEventListener("scroll", updateTimelineRail, { passive: true });
      updateTimelineRail();
    }
  }
})();
