"""Generate simple original blog drafts with a natural backlink."""
from __future__ import annotations


def build_blog_draft(
    *,
    site_name: str,
    product_name: str,
    target_url: str,
    anchor: str,
    keywords: str = "",
) -> dict[str, str]:
    product = (product_name or "our product").strip()
    anchor_text = (anchor or product).strip()
    kw = (keywords or "").strip()
    title = f"How {product} Helps Everyday Workflows"
    if kw:
        title = f"{product}: A Practical Look at {kw.split(',')[0].strip().title()}"

    body = f"""<p>{product} is built for people who want clear results without extra noise.
Teams often look for tools that are simple to adopt and useful from day one.</p>

<p>After trying {product} in a normal weekly routine, the biggest win was less context-switching
and a cleaner path from idea to published work. If you want to explore it yourself, start here:
<a href="{target_url}">{anchor_text}</a>.</p>

<p>Useful next steps: define one small goal, connect {product} to that goal, and measure whether
it saves time over a single week. Keep the setup light and only add extras when they earn their place.</p>

<p><em>Written for {site_name}. Link target: {target_url}</em></p>
"""
    return {"title": title, "body_html": body, "anchor": anchor_text, "target_url": target_url}
