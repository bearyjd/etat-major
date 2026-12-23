// Draw the diagrams on the Planning page. The escaped source is already in the page, so
// everything here only adds to it. Diagram text is untrusted.
"use strict";
(() => {
  // What a drawing may hold. Links, scripts, images, embedded HTML and animation are not listed.
  const ALLOWED = new Set([
    "svg", "g", "defs", "symbol", "use", "marker", "style", "title", "desc",
    "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan",
    "textPath", "linearGradient", "radialGradient", "stop", "clipPath", "mask", "pattern",
    "filter", "feBlend", "feColorMatrix", "feComposite", "feDropShadow", "feFlood",
    "feGaussianBlur", "feMerge", "feMergeNode", "feOffset",
  ]);

  const MIN_WIDTH = 640;

  function clean(svg) {
    for (const node of [svg, ...svg.querySelectorAll("*")]) {
      if (node.localName === "a") {
        node.replaceWith(...node.childNodes); // keep the shape, drop the link
        continue;
      }
      if (!ALLOWED.has(node.localName)) {
        node.remove();
        continue;
      }
      for (const { name, localName, value } of [...node.attributes]) {
        const leavesPage = localName === "href" && !value.startsWith("#");
        if (leavesPage || name.toLowerCase().startsWith("on")) node.removeAttribute(name);
      }
    }
    return svg;
  }

  async function draw(figure, index) {
    const source = figure.querySelector("pre").textContent;
    const { svg } = await globalThis.mermaid.render(`diagram-drawing-${index}`, source);
    // An SVG document made by DOMParser is inert: nothing runs or loads while it is cleaned.
    const parsed = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement;
    if (parsed.localName !== "svg") throw new Error("not an SVG drawing");
    // On a narrow screen the drawing scrolls in its box instead of shrinking until unreadable.
    const width = Number(parsed.getAttribute("viewBox")?.split(/[\s,]+/)[2]) || 0;
    parsed.style.minWidth = `${Math.min(width, MIN_WIDTH)}px`;
    const host = document.createElement("div");
    // The shadow root keeps the drawing's own styles away from the page.
    host.attachShadow({ mode: "open" }).append(document.importNode(clean(parsed), true));
    figure.querySelector(".drawing").replaceChildren(host);
  }

  async function drawAll() {
    // Mermaid never lets diagram text set these keys, whatever its directives say.
    globalThis.mermaid?.initialize({
      startOnLoad: false,
      securityLevel: "strict",
      suppressErrorRendering: true,
      imageLabels: false,
      linkSchemes: [],
      maxTextSize: 50000,
      maxEdges: 500,
    });
    for (const [index, figure] of [...document.querySelectorAll("[data-diagram]")].entries()) {
      try {
        await draw(figure, index);
        figure.querySelector("details").open = false;
        figure.dataset.state = "drawn";
      } catch (error) {
        const name = figure.querySelector("figcaption").textContent;
        const status = figure.querySelector("[role=status]");
        const reason = String(error?.message ?? error).split("\n")[0].slice(0, 200);
        status.textContent = `${name} could not be drawn. Its source is below. ${reason}`;
        figure.dataset.state = "failed";
      }
    }
  }

  drawAll();
})();
