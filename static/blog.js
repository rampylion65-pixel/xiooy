document.querySelectorAll('.filter').forEach(button => {
  button.setAttribute('aria-pressed', button.classList.contains('active') ? 'true' : 'false');
  button.addEventListener('click', () => {
    document.querySelectorAll('.filter').forEach(b => { b.classList.toggle('active', b === button); b.setAttribute('aria-pressed', b === button ? 'true' : 'false'); });
    document.querySelectorAll('.post-card').forEach(card => { card.hidden = button.dataset.category !== 'All' && card.dataset.category !== button.dataset.category; });
  });
});
