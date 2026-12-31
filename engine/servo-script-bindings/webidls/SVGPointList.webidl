/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

// https://svgwg.org/svg2-draft/shapes.html#InterfaceSVGPointList
// TODO: Changing a point that is in the list does not change the list.
[Exposed=Window]
interface SVGPointList {
  readonly attribute unsigned long length;
  readonly attribute unsigned long numberOfItems;

  undefined clear();
  [NewObject] DOMPoint initialize(DOMPoint newItem);
  [NewObject, Throws] DOMPoint getItem(unsigned long index);
  [NewObject] DOMPoint insertItemBefore(DOMPoint newItem, unsigned long index);
  [NewObject, Throws] DOMPoint replaceItem(DOMPoint newItem, unsigned long index);
  [NewObject, Throws] DOMPoint removeItem(unsigned long index);
  [NewObject] DOMPoint appendItem(DOMPoint newItem);
};
