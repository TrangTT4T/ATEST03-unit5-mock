Feature: Visual appearance
  As a shopper
  I want pages to look as designed
  So that the shop feels trustworthy

  # Each page is compared with its APPROVED baseline for this browser target
  # (visual-baselines/<target>/<page>.png, made in the CI image and reviewed: README,
  # "Visual baselines"). Changing text (the copyright year) is masked; a small amount of
  # anti-aliasing noise is tolerated, a wrong image or a moved element is not.

  @regression @risk-low @REQ-SL-16 @persona-independent
  Scenario: The login page looks as approved
    Given I am on the login page
    Then the "login" page looks as approved

  @regression @risk-low @REQ-SL-16 @area-catalogue-images @area-catalogue-prices
  Scenario: The products page looks as approved
    Given I am logged in
    Then the "products" page looks as approved

  @regression @risk-low @REQ-SL-16 @area-product-description
  Scenario: A product page looks as approved
    Given I am logged in
    When I open the product page of "Sauce Labs Backpack" by its address
    Then the "product-backpack" page looks as approved

  @regression @risk-low @REQ-SL-16 @area-cart-layout
  Scenario: The cart looks as approved
    Given I am logged in
    And my cart holds "Sauce Labs Backpack" and "Sauce Labs Onesie"
    When I open the cart
    Then the "cart" page looks as approved
