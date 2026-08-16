// Demo/sample CDS view - NOT real SAP customer code.
// Clean Core: exposes only released, documented fields for consumption by
// custom side-by-side extensions. Does not select "*".
@AbapCatalog.sqlViewName: 'ZCSALESORDHDR'
@AccessControl.authorizationCheck: #CHECK
@EndUserText.label: 'Sales Order Header (Sample)'
define view Z_C_SalesOrderHeader
  as select from vbak
{
  key vbeln       as SalesOrder,
      vkorg       as SalesOrg,
      erdat       as CreationDate,
      ernam       as CreatedByUser,
      netwr       as NetAmount,
      waerk       as Currency
}
where
  vbtyp = 'C'
