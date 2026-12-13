(() => {
  const edgeData = document.getElementById("parent-edges");
  const canvas = document.querySelector(".tree-canvas");
  const svg = document.querySelector(".tree-connectors");
  const treeScroll = document.querySelector(".tree-scroll");
  if (treeScroll) {
    let dragStart = null;
    let suppressClick = false;
    let clickResetTimer;

    treeScroll.addEventListener("pointerdown", (event) => {
      if (event.pointerType !== "mouse" || event.button !== 0) return;
      dragStart = {
        pointerId: event.pointerId,
        x: event.clientX,
        y: event.clientY,
        scrollLeft: treeScroll.scrollLeft,
        scrollTop: treeScroll.scrollTop,
        moved: false,
      };
    });

    window.addEventListener("pointermove", (event) => {
      if (!dragStart || event.pointerId !== dragStart.pointerId) return;
      const deltaX = event.clientX - dragStart.x;
      const deltaY = event.clientY - dragStart.y;
      if (!dragStart.moved && Math.hypot(deltaX, deltaY) > 4) {
        dragStart.moved = true;
        treeScroll.classList.add("is-dragging");
      }
      if (dragStart.moved) {
        treeScroll.scrollLeft = dragStart.scrollLeft - deltaX;
        treeScroll.scrollTop = dragStart.scrollTop - deltaY;
      }
    });

    function stopDragging(event) {
      if (!dragStart || event.pointerId !== dragStart.pointerId) return;
      if (dragStart.moved) {
        suppressClick = true;
        window.clearTimeout(clickResetTimer);
        clickResetTimer = window.setTimeout(() => {
          suppressClick = false;
        }, 0);
      }
      dragStart = null;
      treeScroll.classList.remove("is-dragging");
    }

    window.addEventListener("pointerup", stopDragging);
    window.addEventListener("pointercancel", stopDragging);
    treeScroll.addEventListener("click", (event) => {
      if (!suppressClick) return;
      event.preventDefault();
      event.stopPropagation();
      suppressClick = false;
      window.clearTimeout(clickResetTimer);
    }, true);
  }

  if (edgeData && canvas && svg) {
    const edges = JSON.parse(edgeData.textContent);
    const namespace = "http://www.w3.org/2000/svg";

    function drawLines() {
      svg.replaceChildren();
      const width = canvas.scrollWidth;
      const height = canvas.scrollHeight;
      svg.setAttribute("width", width);
      svg.setAttribute("height", height);
      svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
      const canvasRect = canvas.getBoundingClientRect();
      const cards = new Map(
        [...canvas.querySelectorAll("[data-person-id]")].map((card) => [
          Number(card.dataset.personId),
          card,
        ]),
      );

      const connections = new Map();
      for (const edge of edges) {
        const parent = cards.get(edge.parent);
        const child = cards.get(edge.child);
        if (!parent || !child) continue;

        let source = parent;
        const couple = parent.closest(".couple");
        if (couple && [...couple.querySelectorAll("[data-person-id]")].some(
          (card) => Number(card.dataset.personId) !== edge.parent,
        )) {
          source = couple;
        }
        if (!connections.has(source)) connections.set(source, new Set());
        connections.get(source).add(child);
      }

      for (const [source, children] of connections) {
        const sourceRect = source.getBoundingClientRect();
        const sourceX = sourceRect.left + sourceRect.width / 2 - canvasRect.left;
        const sourceY = sourceRect.bottom - canvasRect.top;
        const childPoints = [...children].map((child) => {
          const rect = child.getBoundingClientRect();
          return {
            x: rect.left + rect.width / 2 - canvasRect.left,
            y: rect.top - canvasRect.top,
          };
        });
        const branchY = sourceY + (
          Math.min(...childPoints.map((point) => point.y)) - sourceY
        ) / 2;
        const branchLeft = Math.min(sourceX, ...childPoints.map((point) => point.x));
        const branchRight = Math.max(sourceX, ...childPoints.map((point) => point.x));
        const path = document.createElementNS(namespace, "path");
        const segments = [
          `M ${sourceX} ${sourceY} V ${branchY}`,
          `M ${branchLeft} ${branchY} H ${branchRight}`,
          ...childPoints.map((point) => `M ${point.x} ${branchY} V ${point.y}`),
        ];
        path.setAttribute("d", segments.join(" "));
        path.setAttribute("fill", "none");
        path.setAttribute("stroke", "#a9bbb5");
        path.setAttribute("stroke-width", "2");
        svg.append(path);
      }
    }

    window.addEventListener("resize", drawLines);
    document.addEventListener("fullscreenchange", drawLines);
    window.addEventListener("load", drawLines, { once: true });
    requestAnimationFrame(drawLines);
  }

  const treeMain = document.querySelector(".tree-main");
  const downloadTreeButton = document.querySelector(".download-tree-png");
  if (downloadTreeButton && canvas) {
    const exportStatus = document.querySelector(".tree-export-status");
    const treeName = document.querySelector(".tree-heading .eyebrow")?.textContent.trim()
      || "family-tree";
    const focusName = document.querySelector(".tree-heading h1")?.textContent.trim() || "";

    function relativeRect(element, canvasRect) {
      const rect = element.getBoundingClientRect();
      return {
        x: rect.left - canvasRect.left,
        y: rect.top - canvasRect.top,
        width: rect.width,
        height: rect.height,
      };
    }

    function roundedRect(context, x, y, width, height, radius) {
      context.beginPath();
      context.moveTo(x + radius, y);
      context.arcTo(x + width, y, x + width, y + height, radius);
      context.arcTo(x + width, y + height, x, y + height, radius);
      context.arcTo(x, y + height, x, y, radius);
      context.arcTo(x, y, x + width, y, radius);
      context.closePath();
    }

    function drawExportTree() {
      const width = Math.ceil(canvas.scrollWidth);
      const height = Math.ceil(canvas.scrollHeight) + 76;
      const scale = Math.min(
        2,
        8192 / Math.max(width, height),
        Math.sqrt(20000000 / (width * height)),
      );
      if (!Number.isFinite(scale) || scale <= 0) {
        throw new Error("The tree is too large to export.");
      }
      const imageCanvas = document.createElement("canvas");
      imageCanvas.width = Math.max(1, Math.floor(width * scale));
      imageCanvas.height = Math.max(1, Math.floor(height * scale));
      const context = imageCanvas.getContext("2d");
      if (!context) throw new Error("PNG export is not supported by this browser.");
      context.scale(scale, scale);
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, width, height);

      context.fillStyle = "#1d332d";
      context.font = "700 19px system-ui, -apple-system, Segoe UI, sans-serif";
      context.fillText(treeName, 24, 32);
      context.fillStyle = "#65756f";
      context.font = "14px system-ui, -apple-system, Segoe UI, sans-serif";
      context.fillText(focusName, 24, 56);

      const canvasRect = canvas.getBoundingClientRect();
      if (svg) {
        for (const path of svg.querySelectorAll("path")) {
          context.save();
          context.translate(0, 76);
          context.strokeStyle = path.getAttribute("stroke") || "#a9bbb5";
          context.lineWidth = Number(path.getAttribute("stroke-width")) || 2;
          context.stroke(new Path2D(path.getAttribute("d")));
          context.restore();
        }
      }

      for (const line of canvas.querySelectorAll(".couple-link")) {
        const rect = relativeRect(line, canvasRect);
        const style = window.getComputedStyle(line);
        context.beginPath();
        context.setLineDash(line.classList.contains("is-unmarried") ? [5, 4] : []);
        context.strokeStyle = style.borderTopColor;
        context.lineWidth = parseFloat(style.borderTopWidth) || 2;
        context.moveTo(rect.x, rect.y + rect.height / 2 + 76);
        context.lineTo(rect.x + rect.width, rect.y + rect.height / 2 + 76);
        context.stroke();
        context.setLineDash([]);
      }

      for (const row of canvas.querySelectorAll(".generation-row")) {
        const heading = row.querySelector("h2");
        if (heading) {
          const rect = relativeRect(heading, canvasRect);
          const style = window.getComputedStyle(heading);
          context.fillStyle = style.color;
          context.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
          context.textAlign = "center";
          context.textBaseline = "alphabetic";
          context.fillText(
            style.textTransform === "uppercase"
              ? heading.textContent.trim().toUpperCase()
              : heading.textContent.trim(),
            rect.x + rect.width / 2,
            rect.y + parseFloat(style.fontSize) + 76,
          );
        }
      }

      for (const card of canvas.querySelectorAll(".person-card")) {
        const rect = relativeRect(card, canvasRect);
        const style = window.getComputedStyle(card);
        const leftBorder = parseFloat(style.borderLeftWidth);
        const paddingLeft = parseFloat(style.paddingLeft);
        const y = rect.y + 76;
        context.fillStyle = style.backgroundColor;
        context.strokeStyle = style.borderTopColor;
        context.lineWidth = parseFloat(style.borderTopWidth) || 1;
        roundedRect(context, rect.x, y, rect.width, rect.height, 9);
        context.fill();
        context.stroke();
        context.strokeStyle = style.borderLeftColor;
        context.lineWidth = leftBorder;
        context.beginPath();
        context.moveTo(rect.x + leftBorder / 2, y + 9);
        context.lineTo(rect.x + leftBorder / 2, y + rect.height - 9);
        context.stroke();
        if (card.classList.contains("is-focus")) {
          context.strokeStyle = "#b5dfd1";
          context.lineWidth = 2;
          roundedRect(context, rect.x - 2, y - 2, rect.width + 4, rect.height + 4, 11);
          context.stroke();
        }

        const name = card.querySelector(".card-name");
        const birthYear = card.querySelector(".birth-year");
        if (!name) continue;
        const nameStyle = window.getComputedStyle(name);
        const birthStyle = birthYear ? window.getComputedStyle(birthYear) : null;
        const hasBirthYear = Boolean(birthYear);
        const textX = rect.x + leftBorder + paddingLeft;
        const textRight = rect.x + rect.width - parseFloat(style.paddingRight);
        context.save();
        context.beginPath();
        context.rect(textX, y, textRight - textX, rect.height);
        context.clip();
        context.textAlign = "left";
        context.textBaseline = "middle";
        context.fillStyle = nameStyle.color;
        context.font = `${nameStyle.fontWeight} ${nameStyle.fontSize} ${nameStyle.fontFamily}`;
        context.fillText(
          name.textContent.trim(),
          textX,
          y + rect.height / 2 - (hasBirthYear ? 8 : 0),
        );
        if (hasBirthYear && birthStyle) {
          context.fillStyle = birthStyle.color;
          context.font = `${birthStyle.fontWeight} ${birthStyle.fontSize} ${birthStyle.fontFamily}`;
          context.fillText(
            birthYear.textContent.trim(),
            textX,
            y + rect.height / 2 + 10,
          );
        }
        context.restore();
      }
      return imageCanvas;
    }

    downloadTreeButton.addEventListener("click", () => {
      if (exportStatus) exportStatus.textContent = "";
      try {
        const imageCanvas = drawExportTree();
        const link = document.createElement("a");
        link.href = imageCanvas.toDataURL("image/png");
        link.download = `${[treeName, focusName, "family-tree"]
          .filter(Boolean)
          .join("-")
          .replace(/[^a-z0-9_-]+/gi, "-")
          .replace(/^-|-$/g, "")
          .toLowerCase()}.png`;
        document.body.append(link);
        link.click();
        link.remove();
      } catch (error) {
        if (exportStatus) {
          exportStatus.textContent = error instanceof Error
            ? error.message
            : "Could not download the tree as a PNG.";
        }
      }
    });
  }

  const fullscreenToggle = document.querySelector(".fullscreen-toggle");
  if (treeMain && fullscreenToggle) {
    const fullscreenStatus = document.querySelector(".fullscreen-status");

    function updateFullscreenButton() {
      const isFullscreen = document.fullscreenElement === treeMain
        || treeMain.classList.contains("is-fullscreen");
      fullscreenToggle.textContent = isFullscreen ? "Close full screen" : "Full screen";
      fullscreenToggle.setAttribute("aria-pressed", String(isFullscreen));
      fullscreenToggle.setAttribute(
        "aria-label",
        isFullscreen ? "Close full screen tree" : "Show tree full screen",
      );
    }

    fullscreenToggle.addEventListener("click", async () => {
      if (fullscreenStatus) fullscreenStatus.textContent = "";
      try {
        if (document.fullscreenElement === treeMain) {
          await document.exitFullscreen();
        } else if (document.fullscreenElement) {
          await document.exitFullscreen();
        } else if (treeMain.requestFullscreen) {
          await treeMain.requestFullscreen();
        } else {
          treeMain.classList.toggle("is-fullscreen");
        }
      } catch {
        if (fullscreenStatus) {
          fullscreenStatus.textContent = "Full screen could not be opened. Check your browser permissions.";
        }
      }
      updateFullscreenButton();
      window.dispatchEvent(new Event("resize"));
    });

    document.addEventListener("fullscreenchange", updateFullscreenButton);
    updateFullscreenButton();
  }

})();
