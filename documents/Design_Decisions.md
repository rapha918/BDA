# 4. Justification of Design Decisions

## 4.1. Entity Separation

- Both models separate customer, product and invoice information to organize the data and avoid unnecessary duplication. However, they use different structures to represent invoice items.

## 4.2. Relational Model (SQL)

- The SQL model uses separate tables connected through primary and foreign keys. This approach promotes data normalization, reduces redundancy and ensures referential integrity.
- Invoice items are stored as separate rows in `invoice_lines`, allowing each product in an invoice to be represented independently.
- Countries are also stored in a separate table to avoid repeating country names and maintain data consistency.

## 4.3. Document Model (MongoDB)

- The MongoDB model uses four collections and takes advantage of document embedding. Instead of storing each invoice item as a separate document, all items belonging to the same invoice are embedded in an `items` array within the corresponding `orders` document.
- This makes it easier to retrieve an order together with all its items, while customers and products remain in separate collections to avoid unnecessary duplication.

## 4.4. References and Country Attribute

- Both models maintain relationships between customers, invoices and products through their identifiers. However, SQL enforces relationships using foreign keys, whereas MongoDB uses document references through identifiers.
- The country is associated with each invoice rather than with the customer, since the same customer may have invoices associated with different countries.
- In SQL, countries are stored in a separate table and referenced through `country_id`, while MongoDB stores the country name directly in the `invoices` document.

## 4.5. Additional Attribute

- A `stock` attribute was added to products in both models. Although it is not included in the original dataset, it introduces inventory information and enables additional stock-related queries.