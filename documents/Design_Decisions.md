# 4. Justification of Design Decisions

## 4.1. Entity Separation

- Both models represent users, products, orders and invoices, but organize their information differently according to the characteristics of each database model.

## 4.2. Relational Model (SQL)

- The SQL model uses separate tables connected through primary and foreign keys. This approach promotes data normalization, reduces redundancy and ensures referential integrity.
- Order items are stored as separate rows in `order_lines`, allowing each product in an order to be represented independently.
- Countries are stored in a separate table to avoid repeating country names and maintain data consistency.
- Orders and invoices are represented in separate tables, connected through a one-to-one relationship.

## 4.3. Document Model (MongoDB)

- The MongoDB model uses three collections: `customers`, `products` and `orders`.
- The `orders` collection is the main collection. It embeds order items in an `items` array and invoice information in an `invoice` object, avoiding the need for separate collections for these one-to-many and one-to-one relationships.
- Customer identifiers and names are duplicated within orders, while product identifiers and descriptions are duplicated within each embedded item. This denormalization allows orders to be retrieved with their main related information without accessing other collections.
- The original customer and product information remains available in their respective collections. Product stock is only stored in the `products` collection.

## 4.4. References and Country Attribute

- SQL enforces relationships through foreign keys, whereas MongoDB combines embedded documents with references through identifiers.
- Customer information is embedded in orders, while product information is partially embedded in each order item. The identifiers allow these records to be associated with their respective collections.
- The country is associated with each order rather than with the customer, since the same customer may have orders associated with different countries. SQL stores countries in a separate table, whereas MongoDB stores the country name directly in each order.

## 4.5. Additional Attributes

- A `stock` attribute was added to products in both models. Although it is not included in the original dataset, it introduces inventory information and enables additional stock-related queries.
- `total_amount` and `total_items` are stored in orders as computed attributes, avoiding the need to recalculate these values for every query.
- A `canceled` attribute was also added to represent the cancellation status of an order.