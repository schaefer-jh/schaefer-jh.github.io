---
title: Research
heading: Research
subheading: "How disease-relevant protein assemblies are built, and how their cellular environment shapes them"
banner: /static/img/research/banner-ceramide.jpg
banner_credit: "Ceramide synthase in liposomes, rendered in Blender"
description: "Research themes: amyloid in cellular context, membrane enzymes of lipid metabolism, signaling filaments and cryo-EM methods."
---

<!-- DRAFT TEXT: drafted from your CV. Edit freely: this is the page reviewers of a faculty application will read. -->

Proteins rarely act alone. They assemble into fibrils, filaments and membrane-embedded complexes
whose architecture decides whether a cell stays healthy. I combine **single-particle cryo-EM**,
**cryo-electron tomography**, biochemistry and custom image-processing pipelines to see these
assemblies at high resolution, ideally in the tissue or membrane where they act.

{% for t in site.data.research %}
<section class="theme">
  <div class="theme-img"><img src="{{ t.image }}" alt="{{ t.alt }}" loading="lazy"></div>
  <div>
    <h2>{{ t.title }}</h2>
    {{ t.text | markdownify }}
  </div>
</section>
{% endfor %}
