import { useScroll, useTransform } from "motion/react";
import * as motion from "motion/react-client";
import { useRef } from "react";
import { useDesigns } from "@/lib/api";

/** The designs glide sideways while the page scrolls. Below them, plainly, what the system cannot do yet. */
export function Collection() {
  const section = useRef<HTMLElement>(null);
  const designs = useDesigns().data;
  const { scrollYProgress } = useScroll({ target: section, offset: ["start end", "end start"] });
  const x = useTransform(scrollYProgress, [0, 1], ["4%", "-42%"]);
  return (
    <section ref={section} className="overflow-hidden py-28 lg:py-40">
      <h2 className="display mx-auto max-w-[90rem] px-6 text-[clamp(2.75rem,7.5vw,7.5rem)] lg:px-12">It knows every design</h2>
      <motion.ul style={{ x }} className="mt-14 flex w-max gap-5 px-6 lg:px-12">
        {designs?.map((d) => (
          <li key={d.design_id} className="w-72 lg:w-96">
            <img src={`/pieces/${d.design_id}.jpg`} alt="" loading="lazy" onError={(e) => { e.currentTarget.onerror = null; e.currentTarget.src = d.golden_url; }}
              className="aspect-square w-full rounded-card object-cover" />
            <p className="mt-3 flex justify-between gap-4 text-lg font-medium">{d.name} <span className="text-muted-foreground">{d.stones} {d.stones === 1 ? "stone" : "stones"}</span></p>
          </li>
        ))}
      </motion.ul>
      <div className="mx-auto mt-24 grid max-w-[90rem] gap-x-16 gap-y-8 px-6 lg:grid-cols-[1fr_2fr] lg:px-12">
        <h2 className="text-3xl">What it cannot do yet</h2>
        <ul className="grid gap-8 text-lg sm:grid-cols-3">
          <li><strong className="block">Real photos</strong><span className="text-muted-foreground">It has only learned from computer-made pictures.</span></li>
          <li><strong className="block">Small surface damage</strong><span className="text-muted-foreground">It still misses the scratch and the dent in our own samples.</span></li>
          <li><strong className="block">Work alone</strong><span className="text-muted-foreground">Too many pieces still go to a person, and some defects slip through.</span></li>
        </ul>
      </div>
    </section>
  );
}
