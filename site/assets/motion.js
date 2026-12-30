/* State motion only, in the Hallmark / Garden direction. */
(() => {
  if (!window.gsap) return;
  const gsap = window.gsap;
  const mm = gsap.matchMedia();

  mm.add("(prefers-reduced-motion: no-preference)", () => {
    const pressable = [
      ".th-button",
      ".th-choice",
      ".th-round-button",
      ".th-icon-button",
      ".th-facade-card-action",
      ".th-project-enter",
      ".plan-header-nav button",
      ".plan-header-end button"
    ].join(",");
    let pressed = null;
    let switchTimer = 0;

    const rest = (element) => {
      if (!element) return;
      gsap.to(element, { scale: 1, duration: 0.16, ease: "power2.out", overwrite: "auto", clearProps: "transform" });
    };

    const onPress = (event) => {
      if (event.button !== undefined && event.button !== 0) return;
      const target = event.target instanceof Element ? event.target.closest(pressable) : null;
      if (!target || target.disabled) return;
      if (pressed && pressed !== target) rest(pressed);
      pressed = target;
      gsap.to(target, { scale: 0.97, duration: 0.1, ease: "power2.out", overwrite: "auto" });
    };

    const onRelease = () => {
      if (!pressed) return;
      rest(pressed);
      pressed = null;
    };

    const onPointerOut = (event) => {
      if (pressed && event.target === pressed) onRelease();
    };

    const onNavClick = (event) => {
      if (!(event.target instanceof Element) || !event.target.closest(".source-editor .plan-header-nav button")) return;
      window.clearTimeout(switchTimer);
      switchTimer = window.setTimeout(() => {
        const targets = gsap.utils.toArray(".source-editor .tab-surface > *");
        if (!targets.length) return;
        gsap.timeline({ defaults: { duration: 0.2, ease: "power3.out" } })
          .fromTo(
            targets,
            { autoAlpha: 0, y: 6 },
            { autoAlpha: 1, y: 0, clearProps: "opacity,visibility,transform" }
          );
      }, 70);
    };

    document.addEventListener("pointerdown", onPress, true);
    document.addEventListener("pointerup", onRelease, true);
    document.addEventListener("pointercancel", onRelease, true);
    document.addEventListener("pointerout", onPointerOut, true);
    window.addEventListener("blur", onRelease);
    document.addEventListener("click", onNavClick, true);

    return () => {
      document.removeEventListener("pointerdown", onPress, true);
      document.removeEventListener("pointerup", onRelease, true);
      document.removeEventListener("pointercancel", onRelease, true);
      document.removeEventListener("pointerout", onPointerOut, true);
      window.removeEventListener("blur", onRelease);
      document.removeEventListener("click", onNavClick, true);
      window.clearTimeout(switchTimer);
      if (pressed) gsap.set(pressed, { clearProps: "transform" });
    };
  });
})();
