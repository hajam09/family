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
    const layoutToggle = document.querySelector(".tree-layout-toggle");

    function drawLines() {
      svg.replaceChildren();
      const vertical = canvas.classList.contains("is-vertical");
      const rows = [...canvas.querySelectorAll(".generation-row")];
      const rowGeneration = (row) => Number(
        [...row.classList]
          .find((name) => /^generation--?\d+$/.test(name))
          ?.slice("generation-".length),
      );
      for (const row of rows) {
        row.style.marginBottom = "";
        row.style.marginRight = "";
        row.style.width = "";
        row.style.height = "";
        row.style.flex = "";
        const people = row.querySelector(".generation-people");
        if (people) {
          people.style.width = "";
          people.style.height = "";
          people.style.position = "";
        }
        for (const item of people?.children || []) {
          item.style.marginTop = "";
          item.style.marginRight = "";
          item.style.width = "";
          item.style.height = "";
          item.style.flexBasis = "";
          item.style.position = "";
          item.style.left = "";
          item.style.top = "";
        }
      }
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

      if (!vertical) {
        const unitsByRow = new Map();
        const unitByPerson = new Map();
        let nextUnitId = 0;
        for (const row of rows) {
          const generation = rowGeneration(row);
          const units = [...row.querySelector(".generation-people").children].map(
            (element) => {
              const unit = {
                id: nextUnitId++,
                generation,
                element,
                people: [...element.querySelectorAll("[data-person-id]")],
                parentIds: new Set(),
                width: element.getBoundingClientRect().width,
              };
              for (const person of unit.people) {
                unitByPerson.set(Number(person.dataset.personId), unit);
              }
              return unit;
            },
          );
          unitsByRow.set(generation, units);
        }

        for (const edge of edges) {
          const parent = unitByPerson.get(edge.parent);
          const child = unitByPerson.get(edge.child);
          if (!parent || !child || child.generation !== parent.generation + 1) continue;
          child.parentIds.add(parent.id);
        }

        const siblingGap = 28;
        const familyGap = 72;
        const childSpacing = (children, index) => {
          if (index >= children.length - 1) return 0;
          return children[index].children.length || children[index + 1].children.length
            ? familyGap
            : siblingGap;
        };
        const generations = [...unitsByRow.keys()].sort((a, b) => a - b);
        for (const generation of generations) {
          const units = unitsByRow.get(generation);
          const parentOrder = new Map(
            units.map((unit, index) => [unit.id, index]),
          );
          for (const child of unitsByRow.get(generation + 1) || []) {
            child.primaryParent = [...child.parentIds].sort(
              (a, b) => parentOrder.get(a) - parentOrder.get(b),
            )[0];
          }
        }

        for (const units of unitsByRow.values()) {
          for (const unit of units) unit.children = [];
        }
        for (const units of unitsByRow.values()) {
          for (const unit of units) {
            unit.children = (unitsByRow.get(unit.generation + 1) || [])
              .filter((child) => child.primaryParent === unit.id);
          }
        }

        for (const generation of [...generations].reverse()) {
          for (const unit of unitsByRow.get(generation)) {
            const childWidth = unit.children.reduce(
              (width, child, index) => width
                + child.layoutWidth
                + childSpacing(unit.children, index),
              0,
            );
            unit.layoutWidth = Math.max(unit.width, childWidth);
          }
        }

        const roots = [...unitsByRow.values()]
          .flat()
          .filter((unit) => unit.primaryParent === undefined)
          .sort((a, b) => (
            a.generation - b.generation
            || unitsByRow.get(a.generation).indexOf(a)
              - unitsByRow.get(b.generation).indexOf(b)
          ));
        let nextRootX = 0;
        function positionFamily(unit, left) {
          unit.left = left;
          unit.element.style.position = "absolute";
          unit.element.style.left = `${left}px`;
          unit.element.style.top = "0";
          unit.element.style.width = `${unit.layoutWidth}px`;
          unit.element.style.flexBasis = `${unit.layoutWidth}px`;

          const childWidth = unit.children.reduce(
            (width, child, index) => width
              + child.layoutWidth
              + childSpacing(unit.children, index),
            0,
          );
          let childLeft = left + (unit.layoutWidth - childWidth) / 2;
          for (const [index, child] of unit.children.entries()) {
            positionFamily(child, childLeft);
            childLeft += child.layoutWidth + childSpacing(unit.children, index);
          }
        }
        for (const root of roots) {
          positionFamily(root, nextRootX);
          nextRootX += root.layoutWidth + familyGap;
        }

        const layoutWidth = Math.max(0, nextRootX - familyGap);
        for (const row of rows) {
          const people = row.querySelector(".generation-people");
          if (!people) continue;
          people.style.position = "relative";
          people.style.width = `${layoutWidth}px`;
          row.style.width = `${layoutWidth}px`;
        }
      }

      if (vertical) {
        const unitsByRow = new Map();
        const unitByPerson = new Map();
        let nextUnitId = 0;
        for (const row of rows) {
          const generation = rowGeneration(row);
          const units = [...row.querySelector(".generation-people").children].map(
            (element) => {
              const unit = {
                id: nextUnitId++,
                generation,
                element,
                people: [...element.querySelectorAll("[data-person-id]")],
                parentIds: new Set(),
                width: element.getBoundingClientRect().width,
                height: element.getBoundingClientRect().height,
              };
              for (const person of unit.people) {
                unitByPerson.set(Number(person.dataset.personId), unit);
              }
              return unit;
            },
          );
          unitsByRow.set(generation, units);
        }

        for (const edge of edges) {
          const parent = unitByPerson.get(edge.parent);
          const child = unitByPerson.get(edge.child);
          if (!parent || !child || child.generation !== parent.generation + 1) continue;
          child.parentIds.add(parent.id);
        }

        const generations = [...unitsByRow.keys()].sort((a, b) => a - b);
        for (const generation of generations) {
          const units = unitsByRow.get(generation);
          const parentOrder = new Map(units.map((unit, index) => [unit.id, index]));
          for (const child of unitsByRow.get(generation + 1) || []) {
            child.primaryParent = [...child.parentIds].sort(
              (a, b) => parentOrder.get(a) - parentOrder.get(b),
            )[0];
          }
        }

        for (const units of unitsByRow.values()) {
          for (const unit of units) unit.children = [];
        }
        for (const units of unitsByRow.values()) {
          for (const unit of units) {
            unit.children = (unitsByRow.get(unit.generation + 1) || [])
              .filter((child) => child.primaryParent === unit.id);
          }
        }

        const siblingGap = 24;
        const familyGap = 56;
        const childSpacing = (children, index) => {
          if (index >= children.length - 1) return 0;
          return children[index].children.length || children[index + 1].children.length
            ? familyGap
            : siblingGap;
        };
        for (const generation of [...generations].reverse()) {
          for (const unit of unitsByRow.get(generation)) {
            const childHeight = unit.children.reduce(
              (height, child, index) => height
                + child.layoutHeight
                + childSpacing(unit.children, index),
              0,
            );
            unit.layoutHeight = Math.max(unit.height, childHeight);
          }
        }

        const roots = [...unitsByRow.values()]
          .flat()
          .filter((unit) => unit.primaryParent === undefined)
          .sort((a, b) => (
            a.generation - b.generation
            || unitsByRow.get(a.generation).indexOf(a)
              - unitsByRow.get(b.generation).indexOf(b)
          ));
        let nextRootY = 0;
        function positionFamily(unit, top) {
          unit.element.style.position = "absolute";
          unit.element.style.top = `${top}px`;
          unit.element.style.left = "0";
          unit.element.style.height = `${unit.layoutHeight}px`;
          unit.element.style.flexBasis = `${unit.layoutHeight}px`;

          const childHeight = unit.children.reduce(
            (height, child, index) => height
              + child.layoutHeight
              + childSpacing(unit.children, index),
            0,
          );
          let childTop = top + (unit.layoutHeight - childHeight) / 2;
          for (const [index, child] of unit.children.entries()) {
            positionFamily(child, childTop);
            childTop += child.layoutHeight + childSpacing(unit.children, index);
          }
        }
        for (const root of roots) {
          positionFamily(root, nextRootY);
          nextRootY += root.layoutHeight + familyGap;
        }

        const layoutHeight = Math.max(0, nextRootY - familyGap);
        for (const row of rows) {
          const people = row.querySelector(".generation-people");
          if (!people) continue;
          const rowWidth = Math.max(
            0,
            ...(unitsByRow.get(rowGeneration(row)) || []).map((unit) => unit.width),
          );
          people.style.position = "relative";
          people.style.width = `${rowWidth}px`;
          people.style.height = `${layoutHeight}px`;
          row.style.width = `${rowWidth}px`;
          row.style.height = `${layoutHeight + 24}px`;
          row.style.flex = `0 0 ${rowWidth}px`;
        }
      }

      const branchesByRow = new Map();
      for (const [source, children] of connections) {
        const sourceRow = source.closest(".generation-row");
        if (!sourceRow) continue;
        const sourceRect = source.getBoundingClientRect();
        const sourceX = vertical
          ? sourceRect.right - canvasRect.left
          : sourceRect.left + sourceRect.width / 2 - canvasRect.left;
        const sourceY = vertical
          ? sourceRect.top + sourceRect.height / 2
          : sourceRect.bottom - canvasRect.top;
        const childPoints = [...children].map((child) => {
          const rect = child.getBoundingClientRect();
          return vertical
            ? {y: rect.top + rect.height / 2}
            : {x: rect.left + rect.width / 2 - canvasRect.left};
        });
        const branch = {
          source,
          children: [...children],
          left: vertical
            ? Math.min(sourceY, ...childPoints.map((point) => point.y))
            : Math.min(sourceX, ...childPoints.map((point) => point.x)),
          right: vertical
            ? Math.max(sourceY, ...childPoints.map((point) => point.y))
            : Math.max(sourceX, ...childPoints.map((point) => point.x)),
        };
        if (!branchesByRow.has(sourceRow)) branchesByRow.set(sourceRow, []);
        branchesByRow.get(sourceRow).push(branch);
      }

      let maxVerticalLaneCount = 1;
      for (const [sourceRow, branches] of branchesByRow) {
        const lanes = [];
        branches.sort((a, b) => a.left - b.left || a.right - b.right);
        for (const branch of branches) {
          let lane = lanes.findIndex(
            (intervals) => intervals.every(
              ([left, right]) => branch.right + 18 < left || branch.left - 18 > right,
            ),
          );
          if (lane === -1) lane = lanes.length;
          if (!lanes[lane]) lanes[lane] = [];
          lanes[lane].push([branch.left, branch.right]);
          branch.lane = lane;
        }
        if (vertical) {
          maxVerticalLaneCount = Math.max(maxVerticalLaneCount, lanes.length);
        } else {
          sourceRow.style.marginBottom = `${25 + Math.max(0, lanes.length - 1) * 14}px`;
        }
      }

      if (vertical) {
        const generationGap = `${40 + (maxVerticalLaneCount - 1) * 12}px`;
        for (const row of rows) row.style.marginRight = generationGap;
      }

      const width = canvas.scrollWidth;
      const height = canvas.scrollHeight;
      svg.setAttribute("width", width);
      svg.setAttribute("height", height);
      svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
      if (vertical) {
        const defs = document.createElementNS(namespace, "defs");
        svg.append(defs);
      }
      const updatedCanvasRect = canvas.getBoundingClientRect();
      let branchIndex = 0;
      const branchColors = [
        "#527da8",
        "#a45f7e",
        "#56836f",
        "#b07842",
        "#7565a8",
        "#3d8790",
        "#a4514e",
        "#718044",
      ];
      for (const branches of branchesByRow.values()) {
        for (const branch of branches) {
          const branchColor = branchColors[branchIndex % branchColors.length];
          const arrowId = `tree-child-arrow-${branchIndex}`;
          branchIndex += 1;
          const sourceRect = branch.source.getBoundingClientRect();
          const path = document.createElementNS(namespace, "path");
          let segments;
          if (vertical) {
            const sourceX = sourceRect.right - updatedCanvasRect.left;
            const sourceY = sourceRect.top + sourceRect.height / 2 - updatedCanvasRect.top;
            const branchX = sourceX + 12 + branch.lane * 12;
            const childPoints = branch.children.map((child) => {
              const rect = child.getBoundingClientRect();
              return {
                x: rect.left - updatedCanvasRect.left,
                y: rect.top + rect.height / 2 - updatedCanvasRect.top,
              };
            });
            const branchTop = Math.min(sourceY, ...childPoints.map((point) => point.y));
            const branchBottom = Math.max(sourceY, ...childPoints.map((point) => point.y));
            branch.childPoints = childPoints;
            branch.branchX = branchX;
            segments = [
              `M ${sourceX} ${sourceY} H ${branchX}`,
              `M ${branchX} ${branchTop} V ${branchBottom}`,
            ];
          } else {
            const sourceX = sourceRect.left + sourceRect.width / 2 - updatedCanvasRect.left;
            const sourceY = sourceRect.bottom - updatedCanvasRect.top;
            const childPoints = branch.children.map((child) => {
              const rect = child.getBoundingClientRect();
              return {
                x: rect.left + rect.width / 2 - updatedCanvasRect.left,
                y: rect.top - updatedCanvasRect.top,
              };
            });
            const branchY = sourceY + 8 + branch.lane * 14;
            const branchLeft = Math.min(sourceX, ...childPoints.map((point) => point.x));
            const branchRight = Math.max(sourceX, ...childPoints.map((point) => point.x));
            segments = [
              `M ${sourceX} ${sourceY} V ${branchY}`,
              `M ${branchLeft} ${branchY} H ${branchRight}`,
              ...childPoints.map((point) => `M ${point.x} ${branchY} V ${point.y}`),
            ];
          }
          path.setAttribute("d", segments.join(" "));
          path.setAttribute("fill", "none");
          path.setAttribute("stroke", branchColor);
          path.setAttribute("stroke-width", "2");
          svg.append(path);
          if (vertical) {
            const marker = document.createElementNS(namespace, "marker");
            const arrow = document.createElementNS(namespace, "path");
            marker.setAttribute("id", arrowId);
            marker.setAttribute("viewBox", "0 0 6 6");
            marker.setAttribute("refX", "5");
            marker.setAttribute("refY", "3");
            marker.setAttribute("markerWidth", "6");
            marker.setAttribute("markerHeight", "6");
            marker.setAttribute("orient", "auto");
            marker.setAttribute("markerUnits", "userSpaceOnUse");
            arrow.setAttribute("d", "M 0 0 L 6 3 L 0 6 Z");
            arrow.setAttribute("fill", branchColor);
            marker.append(arrow);
            svg.querySelector("defs").append(marker);
            for (const point of branch.childPoints) {
              const childPath = document.createElementNS(namespace, "path");
              childPath.setAttribute("d", `M ${branch.branchX} ${point.y} H ${point.x}`);
              childPath.setAttribute("fill", "none");
              childPath.setAttribute("stroke", branchColor);
              childPath.setAttribute("stroke-width", "2");
              childPath.setAttribute("marker-end", `url(#${arrowId})`);
              svg.append(childPath);
            }
          }
        }
      }
    }

    window.addEventListener("resize", drawLines);
    document.addEventListener("fullscreenchange", drawLines);
    window.addEventListener("load", drawLines, { once: true });
    requestAnimationFrame(drawLines);

    if (layoutToggle) {
      layoutToggle.addEventListener("click", () => {
        const vertical = canvas.classList.toggle("is-vertical");
        layoutToggle.setAttribute("aria-pressed", String(vertical));
        layoutToggle.textContent = vertical ? "Horizontal layout" : "Vertical layout";
        drawLines();
      });
    }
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
