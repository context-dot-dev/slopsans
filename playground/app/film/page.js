export const metadata = { title: 'Less · Slop Sans' };

export default function Film() {
  return (
    <main className="film">
      <header>
        <h1>Slop Sans</h1>
        <a href="/">Try Slop Sans →</a>
      </header>
      <video aria-label="Slop Sans launch film" controls playsInline poster="/poster.jpg" src="/Less.mp4">
        <track kind="captions" srcLang="en" label="English" src="/Less.vtt" />
      </video>
      <small>
        Fictional example with synthetic voices. Passage scores distilled from{' '}
        <a href="https://huggingface.co/ecogpt/dualdet-v3-9b">DualDet-v3-9B</a> by{' '}
        <a href="https://ecogpt.com">EcoGPT</a>.
      </small>
    </main>
  );
}
