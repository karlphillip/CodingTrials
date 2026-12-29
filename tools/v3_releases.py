"""Compatibility for exact, reviewed v3 source bundles. Covered by SHA256SUMS.

The status command adds no code to a trial. Keep its parser compatible with
the initial v3 evaluator. Any other change to the fingerprinted files gets
its own identity by default. Never regenerate this table with the manifest.
"""

EVALUATOR_BY_SOURCE = {
    # Relocated core projects and macOS controller support.
    "54e7d83343eeb37bada746fcda58562b7fc966e44aa13e517da1ea8eb764f9a2":
        "1da336e60bdd14784d25768008ab59f9628f13bca4546a305d16bb35dfffbe33",
    # v3 status CLI -> evaluation release at af1fd167ec0f
    "0ab01582c23e10a42ea7582af71daadc37f39c236f9d08e141366ce56e90ac78":
        "1da336e60bdd14784d25768008ab59f9628f13bca4546a305d16bb35dfffbe33",
}
