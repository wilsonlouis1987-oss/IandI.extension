// Full-screen player for the "Why us" video. lib/home/why-video.js moves it to the end of <body> and opens it.
export default function WhyVideoOverlay() {
  return (
    <div className="wzo" id="wzo" hidden>
      <small>Tap the video to close</small>
    </div>
  );
}
