"! Demo/sample class - NOT real SAP customer code.
"! Reads sales order header data via a released CDS view (Clean Core: no
"! direct access to standard tables like VBAK).
CLASS zcl_sales_order_reader DEFINITION
  PUBLIC
  FINAL
  CREATE PUBLIC.

  PUBLIC SECTION.
    INTERFACES if_zif_sales_order_reader.

    METHODS constructor
      IMPORTING
        io_db_access TYPE REF TO zif_db_access.

  PRIVATE SECTION.
    DATA mo_db_access TYPE REF TO zif_db_access.

    METHODS build_filter
      IMPORTING
        iv_sales_org  TYPE bukrs
      RETURNING
        VALUE(result) TYPE string.

ENDCLASS.


CLASS zcl_sales_order_reader IMPLEMENTATION.

  METHOD constructor.
    mo_db_access = io_db_access.
  ENDMETHOD.

  METHOD if_zif_sales_order_reader~get_orders_for_org.
    DATA(lv_filter) = build_filter( iv_sales_org ).

    TRY.
        result = mo_db_access->select_from_cds(
          iv_cds_view = 'ZC_SALESORDERHEADER'
          iv_filter   = lv_filter ).
      CATCH cx_zcx_db_access INTO DATA(lx_error).
        RAISE EXCEPTION NEW zcx_sales_order_access(
          previous = lx_error ).
    ENDTRY.
  ENDMETHOD.

  METHOD build_filter.
    result = |SalesOrg eq '{ iv_sales_org }'|.
  ENDMETHOD.

ENDCLASS.
