-- Product images hosted by the brands (linked, never copied). Hidden by the API when
-- NUTRIFAST_SHOW_IMAGES=false (public deployments without the brands' agreement).
alter table public.products add column image_url text
  constraint products_image_url_https check (image_url is null or image_url like 'https://%');

comment on column public.products.image_url is 'Image URL on the brand''s own CDN; displayed by link only.';
