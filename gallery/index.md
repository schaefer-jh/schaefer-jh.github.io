---
title: Gallery
heading: Gallery
subheading: "Molecular art: structures rendered in Blender"
banner: /static/img/research/banner-ttr.jpg
description: "Blender renders of cryo-EM structures by Jan-Hannes Schäfer."
---

Scientific illustration is part of how I communicate structures. Images may be reused for
non-commercial teaching with attribution; please ask for anything else.

{% assign items = site.data.gallery %}
<div class="gallery">
{%- for g in items %}
  <figure>
    <a href="{{ g.image }}"><img src="{{ g.image }}" alt="{{ g.caption }}" loading="lazy"></a>
    <figcaption>{{ g.caption }}{% if g.paper %} · <a href="/publications/#{{ g.paper }}">paper</a>{% endif %}</figcaption>
  </figure>
{%- endfor %}
</div>
