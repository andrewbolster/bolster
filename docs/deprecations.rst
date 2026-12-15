Planned breaking changes and deprecations
=========================================

Some outputs are awkward enough that they should change, but changing them silently would break
existing code. For each one the replacement is added first, the old form keeps working unchanged, and
the flip happens in a later minor release. Nothing in this table is removed or changed by the release
that introduces the replacement.

Where a function can warn it emits a ``FutureWarning`` that names the replacement. A column name cannot
warn when it is read, so renamed columns are only documented here and in the docstrings: the new column
is an identical copy added after the existing columns, and the old column stays.

.. list-table::
   :header-rows: 1
   :widths: 28 30 30 12 20

   * - What
     - Replacement
     - How you find out
     - Since
     - Earliest removal
   * - ``nisra.births.get_latest_births()`` called without ``event_type`` returns a ``dict`` of two
       DataFrames (``event_type="both"``).
     - ``nisra.births.get_latest_births_frame()``: one DataFrame with a trailing ``event_type`` column
       (``"registration"`` / ``"occurrence"``). To keep the dict, pass ``event_type="both"``.
     - ``FutureWarning`` only when ``event_type`` is omitted; an explicit ``event_type`` never warns.
     - next release (0.13.2)
     - a future release, not before 0.14.0
   * - ``ni_house_price_index.get_hpi_by_lgd()`` returns a wide frame with tuple column names such as
       ``("Belfast", "Index")``.
     - ``ni_house_price_index.get_hpi_by_lgd_long()``: ``period``, ``lgd``, ``lgd_code``, ``measure``
       (``"Index"`` / ``"Price"``), ``value``.
     - ``FutureWarning`` on every call.
     - next release (0.13.2)
     - a future release, not before 0.14.0
   * - ``dfe.higher_education_enrolments.get_ni_domiciled_enrolments()`` columns ``first_degree_ou_1``,
       ``other_undergraduate_ou_1``, ``postgraduate_ou_1``, ``total_ou_1``, ``ni_heis_incl_ni_ou``
       (``ou`` is the Open University; ``_1`` is the workbook's footnote marker ``(1)``).
     - ``first_degree_open_university``, ``other_undergraduate_open_university``,
       ``postgraduate_open_university``, ``total_open_university``,
       ``ni_heis_incl_ni_open_university`` (identical copies, added last).
     - Documented only (no warning is possible on column access).
     - next release (0.13.2)
     - a future release, not before 0.14.0
   * - ``dfc.universal_credit.get_series("family_types")`` column ``couple_with_child_ren`` (the
       publisher's "Couple with child(ren)" with the parentheses cleaned to underscores).
     - ``couple_with_children`` (identical copy, added last).
     - Documented only (no warning is possible on column access).
     - next release (0.13.2)
     - a future release, not before 0.14.0

Migrating
---------

.. code-block:: python

    from bolster.data_sources import ni_house_price_index
    from bolster.data_sources.nisra import births

    # births: one frame instead of a dict
    frame = births.get_latest_births_frame()
    registrations = frame[frame["event_type"] == "registration"]

    # or keep the dict, silently
    both = births.get_latest_births(event_type="both")

    # house price index: tidy long frame, joinable on lgd_code
    long = ni_house_price_index.get_hpi_by_lgd_long()
    belfast_price = long[(long["lgd"] == "Belfast") & (long["measure"] == "Price")]

Other breaking changes still under discussion (a single year column, one Northern Ireland label,
settlement geography codes, ``lgd_name`` for unallocated PIP claims, the ``Belfast City`` spelling) are
tracked in issues #2489 and #2490 and have no replacement yet.
