/*
 * Demo/sample SAPUI5 controller - NOT real SAP customer code.
 * Side-by-side extension pattern: calls a released OData v4 service,
 * never touches the ABAP backend directly.
 */
sap.ui.define(
  ["sap/ui/core/mvc/Controller", "sap/ui/model/Filter", "sap/ui/model/FilterOperator"],
  function (Controller, Filter, FilterOperator) {
    "use strict";

    return Controller.extend("com.example.salesorders.controller.SalesOrderList", {
      onInit: function () {
        this._oList = this.byId("salesOrderList");
      },

      onFilterBySalesOrg: function (oEvent) {
        const sQuery = oEvent.getParameter("query");
        const oBinding = this._oList.getBinding("items");

        if (!sQuery) {
          oBinding.filter([]);
          return;
        }

        oBinding.filter([
          new Filter("SalesOrg", FilterOperator.EQ, sQuery),
        ]);
      },
    });
  }
);
