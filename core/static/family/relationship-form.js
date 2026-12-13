(() => {
  const relation = document.getElementById("id_relation");
  if (!relation) return;

  const conditionalFields = document.querySelectorAll("[data-relation]");
  const filter = document.getElementById("people-filter");
  const options = document.querySelectorAll("#id_children > div");
  const results = document.getElementById("people-search-results");
  const noMatches = document.getElementById("people-search-empty");

  function updateRelationFields() {
    conditionalFields.forEach((field) => {
      field.hidden = !field.dataset.relation.split(" ").includes(relation.value);
    });
  }

  relation.addEventListener("change", updateRelationFields);
  updateRelationFields();

  if (filter) {
    function filterPeople() {
      const query = filter.value.trim().toLocaleLowerCase();
      let visibleCount = 0;

      options.forEach((option) => {
        const matches = option.textContent.trim().toLocaleLowerCase().includes(query);
        option.hidden = !matches;
        if (matches) visibleCount += 1;
      });

      if (results) {
        results.textContent = query
          ? `${visibleCount} ${visibleCount === 1 ? "person" : "people"} found`
          : `${visibleCount} ${visibleCount === 1 ? "person" : "people"} available`;
      }
      if (noMatches) noMatches.hidden = visibleCount > 0;
    }

    filter.addEventListener("input", filterPeople);
    filterPeople();
  }
})();
