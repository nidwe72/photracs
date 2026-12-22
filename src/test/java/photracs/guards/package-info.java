/**
 * photracs' app-side guards of the framework tests that were split in
 * playground phase D6b (model v5 4.5): each checks what only the photo app
 * has (its 45 entity types, {@code SOURCE_KEY_HISTORY}, its A migration
 * scripts and snapshot, its configuration, its web app's GraphQL documents);
 * the framework half of each runs in the demo {@code cyrodracs_demo}; and
 * {@code PhotoAppDataTest}, the photo app's data that the framework tests
 * moved to the demo in phases D7d and D7e used to check. They
 * start the app's own context ({@code photracs.PhotracsApplication}).
 */
package photracs.guards;
