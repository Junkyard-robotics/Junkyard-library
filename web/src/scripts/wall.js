// The wall: every card starts as a still picture; when it comes on screen its
// motion file is fetched and the plate starts moving, in step with the others.
import { Plate, Clock, pace, startSpeed } from "./plate.js";

export function startWall(root = document, options = {}) {
  const clock = new Clock();
  const state = { paths: true, labels: false, ...options };
  const plates = new Map();
  const loader = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        const box = entry.target;
        loader.unobserve(box);
        fetch(box.dataset.motion)
          .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
          .then((doc) => {
            const plate = new Plate(box, doc, state);
            plates.set(box, plate);
            clock.add(plate, startSpeed(doc.id) * pace(doc));
          })
          .catch(() => {}); // the still picture stays
      }
    },
    { rootMargin: "300px" },
  );
  for (const box of root.querySelectorAll(".plate-box[data-motion]")) loader.observe(box);
  return {
    clock,
    setOption(name, value) {
      state[name] = value;
      for (const plate of plates.values()) {
        plate.options[name] = value;
        plate.apply();
      }
    },
  };
}
