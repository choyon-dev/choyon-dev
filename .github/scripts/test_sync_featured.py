import unittest

from sync_featured import (
    build_repo_row,
    escape_table_cell,
    format_stack_tags,
    render_featured_table,
    replace_marker_section,
)


class SyncFeaturedTests(unittest.TestCase):
    def test_escape_table_cell_handles_pipes_and_newlines(self) -> None:
        self.assertEqual(escape_table_cell("Fast | Clean\nApp   v2"), "Fast \\| Clean App v2")

    def test_format_stack_tags_prefers_override_and_normalizes_topics(self) -> None:
        repo = {"topics": ["nextjs", "tailwindcss", "unknown-topic"], "languages": ["TypeScript"]}
        self.assertEqual(
            format_stack_tags(repo),
            ["Next.js", "Tailwind CSS", "TypeScript"],
        )
        self.assertEqual(
            format_stack_tags(repo, {"stack": ["Custom", "Stack"]}),
            ["Custom", "Stack"],
        )

    def test_build_repo_row_combines_extra_and_live_links(self) -> None:
        repo = {
            "name": "studiospace-client",
            "description": "",
            "url": "https://github.com/choyon-dev/studiospace-client",
            "homepageUrl": "https://studio.example.com",
            "primaryLanguage": "TypeScript",
            "languages": ["TypeScript"],
            "topics": [],
        }
        override = {
            "title": "StudioSpace",
            "description": "Studio booking platform",
            "stack": ["Next.js", "TypeScript"],
            "extraLinks": [{"label": "Server →", "url": "https://github.com/choyon-dev/studiospace-server"}],
        }
        row = build_repo_row(repo, override)
        self.assertEqual(
            row,
            "| **StudioSpace** | Studio booking platform | `Next.js` `TypeScript` | "
            "[Client →](https://github.com/choyon-dev/studiospace-client) · "
            "[Server →](https://github.com/choyon-dev/studiospace-server) · "
            "[Live →](https://studio.example.com) |",
        )

    def test_replace_marker_section_updates_only_between_markers(self) -> None:
        sample = "Header\n<!-- FEATURED_REPOS:START -->\nold\n<!-- FEATURED_REPOS:END -->\nFooter\n"
        updated = replace_marker_section(sample, "new-table")
        self.assertEqual(
            updated,
            "Header\n<!-- FEATURED_REPOS:START -->\nnew-table\n<!-- FEATURED_REPOS:END -->\nFooter\n",
        )

    def test_replace_marker_section_raises_if_markers_missing(self) -> None:
        with self.assertRaises(ValueError):
            replace_marker_section("no markers", "table")

    def test_render_featured_table_builds_markdown_table(self) -> None:
        table = render_featured_table(
            [
                {
                    "name": "Demo",
                    "description": "Demo app",
                    "url": "https://github.com/choyon-dev/Demo",
                    "homepageUrl": "",
                    "primaryLanguage": "TypeScript",
                    "languages": ["TypeScript"],
                    "topics": [],
                }
            ]
        )
        self.assertIn("| Repository | Description | Stack | Link |", table)
        self.assertIn("| **Demo** | Demo app | `TypeScript` | [Repository →](https://github.com/choyon-dev/Demo) |", table)


if __name__ == "__main__":
    unittest.main()
