---
title: Contact
heading: Contact
---

<div class="cards">
<div class="card" markdown="1">

### Email
{{ site.data.profile.email }}

</div>
<div class="card" markdown="1">

### Address
{% for line in site.data.profile.address %}{{ line }}<br>{% endfor %}

</div>
<div class="card" markdown="1">

### Profiles
{% for l in site.data.profile.links %}[{{ l.name }}]({{ l.url }})<br>{% endfor %}

</div>
</div>
