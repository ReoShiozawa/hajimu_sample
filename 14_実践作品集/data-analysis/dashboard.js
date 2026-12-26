// すでにはじむで計算済みの表を操作する。ブラウザー側で損益を再計算しない。
// CSV由来の値はHTML生成時にエスケープ済み。このコードではinnerHTMLを使わない。
(() => {
  'use strict';

  const storeFilter = document.getElementById('store-filter');
  const tableWrappers = [...document.querySelectorAll('[data-table-wrap]')];
  const collator = new Intl.Collator('ja', {
    numeric: true,
    sensitivity: 'base',
  });

  // 店舗と検索語をAND条件で照合し、該当しない行を隠す。
  // data-storeを持たない全体集計表は店舗フィルターの対象外。
  function refresh(wrapper) {
    const table = wrapper.querySelector('table');
    const searchInput = wrapper.querySelector('input');
    const query = (searchInput?.value || '').trim().toLocaleLowerCase('ja');
    const rows = [...table.tBodies[0].rows];
    let visibleCount = 0;

    for (const row of rows) {
      const storeMatches = (
        !storeFilter.value ||
        !row.hasAttribute('data-store') ||
        row.dataset.store === storeFilter.value
      );
      const textMatches = (
        !query || row.textContent.toLocaleLowerCase('ja').includes(query)
      );

      row.hidden = !(storeMatches && textMatches);
      if (!row.hidden) {
        visibleCount++;
      }
    }

    // aria-liveを指定した行数表示にtextContentで結果を反映する。
    wrapper.querySelector('.table-count').textContent = (
      visibleCount.toLocaleString('ja') + ' / ' +
      rows.length.toLocaleString('ja') + ' 件'
    );
    wrapper.querySelector('.empty').hidden = visibleCount !== 0;
  }

  // 数値は桁区切り・%表示の前の値で比較する。
  // 「算出不可」「未設定」は昇順・降順にかかわらず数値の後ろに置く。
  function compareCells(left, right, ascending) {
    const leftNumber = left.dataset.number;
    const rightNumber = right.dataset.number;

    if ((leftNumber === undefined) !== (rightNumber === undefined)) {
      return leftNumber === undefined ? 1 : -1;
    }
    const order = (
      leftNumber !== undefined && rightNumber !== undefined
        ? Number(leftNumber) - Number(rightNumber)
        : collator.compare(left.textContent, right.textContent)
    );
    return ascending ? order : -order;
  }

  // それぞれのテーブルに検索ボタン・見出しのイベントを登録する。
  for (const wrapper of tableWrappers) {
    const table = wrapper.querySelector('table');
    wrapper.querySelector('input')?.addEventListener('input', () => refresh(wrapper));
    const headings = [...table.tHead.rows[0].cells];

    headings.forEach((heading, column) => {
      heading.querySelector('button').addEventListener('click', () => {
        // 同じ見出しをもう一度押すと昇順↔降順を切り替える。
        const ascending = heading.getAttribute('aria-sort') !== 'ascending';
        headings.forEach(item => item.removeAttribute('aria-sort'));
        heading.setAttribute('aria-sort', ascending ? 'ascending' : 'descending');

        // 新しいHTMLを作らず既存のtrを移動すると、選択中の店舗や
        // 検索状態・セルの値を壊さずに並び順だけ変更できる。
        const rows = [...table.tBodies[0].rows];
        rows.sort((left, right) => compareCells(
          left.cells[column], right.cells[column], ascending
        ));
        table.tBodies[0].append(...rows);
        refresh(wrapper);
      });
    });

    refresh(wrapper);
  }

  storeFilter.addEventListener('change', () => tableWrappers.forEach(refresh));
  document.getElementById('print').addEventListener('click', () => window.print());
})();
