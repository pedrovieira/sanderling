/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

//! High-level, safe bindings for JS typed array APIs. Allows creating new
//! typed arrays or wrapping existing JS reflectors, and prevents reinterpreting
//! existing buffers as different types except in well-defined cases.

use std::cell::RefCell;
use std::mem::size_of_val;
use std::ops::Range;
use std::ptr::NonNull;
use std::sync::atomic::{AtomicU64, AtomicU8, Ordering};

use crate::context::JSContext;
use crate::context::NoGC;
use crate::conversions::ConversionResult;
use crate::conversions::FromJSValConvertible;
use crate::conversions::ToJSValConvertible;
use crate::glue::GetFloat32ArrayLengthAndData;
use crate::glue::GetFloat64ArrayLengthAndData;
use crate::glue::GetInt16ArrayLengthAndData;
use crate::glue::GetInt32ArrayLengthAndData;
use crate::glue::GetInt8ArrayLengthAndData;
use crate::glue::GetUint16ArrayLengthAndData;
use crate::glue::GetUint32ArrayLengthAndData;
use crate::glue::GetUint8ArrayLengthAndData;
use crate::glue::GetUint8ClampedArrayLengthAndData;
use crate::jsapi::GetArrayBufferData;
use crate::jsapi::GetArrayBufferLengthAndData;
use crate::jsapi::GetArrayBufferViewLengthAndData;
use crate::jsapi::Heap;
use crate::jsapi::JSObject;
use crate::jsapi::JSTracer;
use crate::jsapi::JS_GetArrayBufferViewType;
use crate::jsapi::JS_GetFloat32ArrayData;
use crate::jsapi::JS_GetFloat64ArrayData;
use crate::jsapi::JS_GetInt16ArrayData;
use crate::jsapi::JS_GetInt32ArrayData;
use crate::jsapi::JS_GetInt8ArrayData;
use crate::jsapi::JS_GetTypedArraySharedness;
use crate::jsapi::JS_GetUint16ArrayData;
use crate::jsapi::JS_GetUint32ArrayData;
use crate::jsapi::JS_GetUint8ArrayData;
use crate::jsapi::JS_GetUint8ClampedArrayData;
use crate::jsapi::Type;
use crate::jsapi::UnwrapArrayBufferView;
use crate::jsapi::UnwrapFloat32Array;
use crate::jsapi::UnwrapFloat64Array;
use crate::jsapi::UnwrapInt16Array;
use crate::jsapi::UnwrapInt32Array;
use crate::jsapi::UnwrapInt8Array;
use crate::jsapi::UnwrapUint16Array;
use crate::jsapi::UnwrapUint32Array;
use crate::jsapi::UnwrapUint8Array;
use crate::jsapi::UnwrapUint8ClampedArray;
use crate::rust::wrappers2::JS_NewFloat32Array;
use crate::rust::wrappers2::JS_NewFloat64Array;
use crate::rust::wrappers2::JS_NewInt16Array;
use crate::rust::wrappers2::JS_NewInt32Array;
use crate::rust::wrappers2::JS_NewInt8Array;
use crate::rust::wrappers2::JS_NewUint16Array;
use crate::rust::wrappers2::JS_NewUint32Array;
use crate::rust::wrappers2::JS_NewUint8Array;
use crate::rust::wrappers2::JS_NewUint8ClampedArray;
use crate::rust::wrappers2::NewArrayBuffer;
use crate::rust::CustomTrace;
use crate::rust::{HandleValue, MutableHandleObject, MutableHandleValue};

use std::cell::Cell;
use std::ptr;

/// Trait that specifies how pointers to wrapped objects are stored. It supports
/// two variants, one with bare pointer (to be rooted on stack using
/// CustomAutoRooter) and wrapped in a Box<Heap<T>>, which can be stored in a
/// heap-allocated structure, to be rooted with JSTraceable-implementing tracers
/// (currently implemented in Servo).
pub trait JSObjectStorage {
    fn as_raw(&self) -> *mut JSObject;
    fn from_raw(raw: *mut JSObject) -> Self;
}

impl JSObjectStorage for *mut JSObject {
    fn as_raw(&self) -> *mut JSObject {
        *self
    }
    fn from_raw(raw: *mut JSObject) -> Self {
        raw
    }
}

impl JSObjectStorage for Box<Heap<*mut JSObject>> {
    fn as_raw(&self) -> *mut JSObject {
        self.get()
    }
    #[cfg_attr(feature = "crown", expect(crown::unrooted_must_root))]
    fn from_raw(raw: *mut JSObject) -> Self {
        let boxed = Box::new(Heap::default());
        boxed.set(raw);
        boxed
    }
}

impl<T: TypedArrayElement, S: JSObjectStorage> FromJSValConvertible for TypedArray<T, S> {
    type Config = ();

    fn from_jsval(
        _cx: &mut JSContext,
        value: HandleValue,
        _option: (),
    ) -> Result<ConversionResult<Self>, ()> {
        if value.get().is_object() {
            Self::from(value.get().to_object()).map(ConversionResult::Success)
        } else {
            Err(())
        }
    }
}

impl<T: TypedArrayElement, S: JSObjectStorage> ToJSValConvertible for TypedArray<T, S> {
    #[inline]
    fn to_jsval(&self, cx: &mut JSContext, rval: MutableHandleValue) {
        ToJSValConvertible::to_jsval(&self.object.as_raw(), cx, rval);
    }
}

pub enum CreateWith<'a, T: 'a> {
    Length(usize),
    Slice(&'a [T]),
}

#[derive(Clone, Copy)]
enum ArrayData<T> {
    NotYetComputed,
    Detached,
    Computed(NonNull<[T]>),
}

/// A typed array wrapper.
///
/// Other threads may write to shared memory at any time, so nothing here borrows it: what is read
/// from it is a copy, and what is written goes there byte by byte.
pub struct TypedArray<T: TypedArrayElement, S: JSObjectStorage> {
    object: S,
    /// Never of shared memory.
    computed: Cell<ArrayData<T::Element>>,
    is_shared: bool,
    /// What was read from shared memory. Each stays as long as this, as slices of it are handed out.
    copies: RefCell<Vec<Box<[T::Element]>>>,
}

unsafe impl<T> CustomTrace for TypedArray<T, *mut JSObject>
where
    T: TypedArrayElement,
{
    fn trace(&self, trc: *mut JSTracer) {
        self.object.trace(trc);
    }
}

impl<T: TypedArrayElement, S: JSObjectStorage> TypedArray<T, S> {
    /// Create a typed array representation that wraps an existing JS reflector.
    /// This operation will fail if attempted on a JS object that does not match
    /// the expected typed array details, or whose memory is shared.
    pub fn from(object: *mut JSObject) -> Result<Self, ()> {
        Self::from_even_shared(object).and_then(|array| match array.is_shared {
            true => Err(()),
            false => Ok(array),
        })
    }

    /// Like `from`, but its memory may be shared. This is for the functions that WebIDL marks with
    /// `[AllowShared]`.
    pub fn from_even_shared(object: *mut JSObject) -> Result<Self, ()> {
        if object.is_null() {
            return Err(());
        }
        unsafe {
            let unwrapped = T::unwrap_array(object);
            if unwrapped.is_null() {
                return Err(());
            }

            Ok(TypedArray {
                object: S::from_raw(unwrapped),
                computed: Cell::new(ArrayData::NotYetComputed),
                is_shared: JS_GetTypedArraySharedness(unwrapped),
                copies: Default::default(),
            })
        }
    }

    /// Where the elements are, if the memory is not shared.
    fn data(&self) -> Option<NonNull<[T::Element]>> {
        if self.is_shared {
            return None;
        }
        if let ArrayData::Computed(data) = self.computed.get() {
            return Some(data);
        }

        let data = unsafe { T::length_and_data(self.object.as_raw()) };
        self.computed.set(if let Some(data) = data {
            ArrayData::Computed(data)
        } else {
            ArrayData::Detached
        });
        data
    }

    /// Returns the number of elements in the underlying typed array.
    pub fn len(&self) -> usize {
        if self.is_shared {
            return self.shared_data().len();
        }
        self.data().map_or(0, |data| data.len())
    }

    /// Where the elements are in shared memory. That only ever grows.
    fn shared_data(&self) -> NonNull<[T::Element]> {
        unsafe { T::length_and_data(self.object.as_raw()) }
            .unwrap_or(NonNull::slice_from_raw_parts(NonNull::dangling(), 0))
    }

    /// The elements of this range, or None if it reaches beyond the end or the buffer is detached.
    /// Of shared memory it is a copy, made with this call.
    pub fn part_safe<'a>(&'a self, no_gc: &'a NoGC, range: Range<usize>) -> Option<&'a [T::Element]> {
        if !self.is_shared {
            return self.as_slice_safe(no_gc)?.get(range);
        }
        let copy = self.copy_of_shared(range)?;
        let place = NonNull::from(&*copy);
        self.copies.borrow_mut().push(copy);
        // SAFETY: nobody touches the copy again until this is dropped.
        Some(unsafe { place.as_ref() })
    }

    /// What others write meanwhile gives torn elements, and no more, as only the copy is ever read
    /// as such.
    fn copy_of_shared(&self, range: Range<usize>) -> Option<Box<[T::Element]>> {
        let data = self.shared_data();
        if range.start > range.end || range.end > data.len() {
            return None;
        }
        let mut copy: Vec<T::Element> = Vec::with_capacity(range.len());
        // SAFETY: the range is in the memory, and the copy has room for it. Any bytes are an
        // element.
        unsafe {
            let from = data.cast::<T::Element>().as_ptr().add(range.start);
            let n = range.len() * size_of::<T::Element>();
            read_shared(from.cast(), copy.as_mut_ptr().cast(), n);
            copy.set_len(range.len());
        }
        Some(copy.into())
    }

    /// Writes the elements there, or none and returns false if they reach beyond the end or the
    /// buffer is detached. Also works on shared memory.
    pub fn write_safe(&mut self, no_gc: &NoGC, start: usize, elements: &[T::Element]) -> bool {
        if self.is_shared {
            return self.write_to_shared(start, elements);
        }
        let place = (start.checked_add(elements.len()))
            .and_then(|end| self.as_mut_slice_safe(no_gc)?.get_mut(start..end));
        place.map(|place| place.copy_from_slice(elements)).is_some()
    }

    fn write_to_shared(&self, start: usize, elements: &[T::Element]) -> bool {
        let data = self.shared_data();
        if start.checked_add(elements.len()).is_none_or(|end| end > data.len()) {
            return false;
        }
        // SAFETY: as above.
        unsafe {
            let to = data.cast::<T::Element>().as_ptr().add(start);
            write_shared(elements.as_ptr().cast(), to.cast(), size_of_val(elements));
        }
        true
    }

    /// # Unsafety
    ///
    /// Returned wrapped pointer to the underlying `JSObject` is meant to be
    /// read-only, modifying it can lead to Undefined Behaviour and violation
    /// of TypedArray API guarantees.
    ///
    /// Practically, this exists only to implement `JSTraceable` trait in Servo
    /// for Box<Heap<*mut JSObject>> variant.
    pub unsafe fn underlying_object(&self) -> &S {
        &self.object
    }

    /// Retrieves an owned data that's represented by the typed array.
    /// Returns None if the underlying buffer is detached.
    pub fn to_vec(&self) -> Option<Vec<T::Element>>
    where
        T::Element: Clone,
    {
        self.part_to_vec(0..self.len())
    }

    /// The elements of this range. Returns None if it reaches beyond the end, or if the underlying
    /// buffer is detached.
    #[allow(deprecated)]
    pub fn part_to_vec(&self, range: Range<usize>) -> Option<Vec<T::Element>>
    where
        T::Element: Clone,
    {
        if self.is_shared {
            return self.copy_of_shared(range).map(Vec::from);
        }
        // This is safe, because we immediately copy from the underlying buffer
        // to an owned collection. Otherwise, one needs to be careful, since
        // the underlying buffer can easily invalidated when transferred with
        // postMessage to another thread (To remedy that, we shouldn't
        // execute any JS code between getting the data pointer and using it).
        unsafe { self.as_slice()?.get(range).map(|slice| slice.to_vec()) }
    }

    /// # Unsafety
    ///
    /// The returned slice can be invalidated if the underlying typed array
    /// is neutered.
    ///
    /// # Panics
    ///
    /// Panics if the underlying data points to a nullptr.
    #[deprecated = "use as_slice_safe instead"]
    pub unsafe fn as_slice(&self) -> Option<&[T::Element]> {
        self.data().map(|data| data.as_ref())
    }

    /// Returns None if the underlying array buffer is detached.
    /// Otherwise, returns Some with the slice data.
    ///
    /// None if the memory is shared, see `part_safe` for that.
    pub fn as_slice_safe<'a>(&self, _no_gc: &'a NoGC) -> Option<&'a [T::Element]> {
        // SAFETY: The slice can only be invalidated by invoking JS engine
        //         behaviour that detaches the underlying typed array.
        //         The slice's lifetime is bounded by the provided NoGC token,
        //         which prevents any JS engine interaction.
        self.data().map(|data| unsafe { data.as_ref() })
    }

    /// # Unsafety
    ///
    /// The returned slice can be invalidated if the underlying typed array
    /// is neutered.
    ///
    /// The underlying `JSObject` can be aliased, which can lead to
    /// Undefined Behavior due to mutable aliasing.
    ///
    /// # Panics
    ///
    /// Panics if the underlying data points to a nullptr.
    #[deprecated = "use as_mut_slice_safe instead"]
    pub unsafe fn as_mut_slice(&mut self) -> Option<&mut [T::Element]> {
        self.data().map(|mut data| data.as_mut())
    }

    pub fn as_mut_slice_safe<'a>(&mut self, _no_gc: &'a NoGC) -> Option<&'a mut [T::Element]> {
        // SAFETY: The slice can only be invalidated by invoking JS engine
        //         behaviour that detaches the underlying typed array.
        //         The slice's lifetime is bounded by the provided NoGC token,
        //         which prevents any JS engine interaction.
        self.data().map(|mut data| unsafe { data.as_mut() })
    }

    /// Return a boolean flag which denotes whether the underlying buffer
    /// is a SharedArrayBuffer.
    pub fn is_shared(&self) -> bool {
        self.is_shared
    }
}

impl<T: TypedArrayElementCreator + TypedArrayElement, S: JSObjectStorage> TypedArray<T, S> {
    /// Create a new JS typed array, optionally providing initial data that will
    /// be copied into the newly-allocated buffer. Returns the new JS reflector.
    pub unsafe fn create(
        cx: &mut JSContext,
        with: CreateWith<T::Element>,
        mut result: MutableHandleObject,
    ) -> Result<(), ()> {
        let length = match with {
            CreateWith::Length(len) => len,
            CreateWith::Slice(slice) => slice.len(),
        };

        result.set(T::create_new(cx, length));
        if result.get().is_null() {
            return Err(());
        }

        if let CreateWith::Slice(data) = with {
            Self::update_raw(data, result.get());
        }

        Ok(())
    }

    ///  Update an existed JS typed array
    pub fn update(&mut self, data: &[T::Element]) {
        if self.is_shared {
            assert!(self.write_to_shared(0, data));
            return;
        }
        unsafe {
            Self::update_raw(data, self.object.as_raw());
        }
    }

    unsafe fn update_raw(data: &[T::Element], result: *mut JSObject) {
        let Some(mut buffer) = T::length_and_data(result) else {
            return;
        };
        assert!(data.len() <= buffer.len());
        ptr::copy_nonoverlapping(
            data.as_ptr(),
            buffer.as_mut().as_mut_ptr(), /* as *mut T::Element*/
            data.len(),
        );
    }
}

/// Also of shared memory, which only `TypedArray::from_even_shared` lets through.
unsafe fn unwrap_buffer(object: *mut JSObject) -> *mut JSObject {
    crate::engine::unwrap_any_buffer(object)
}

/// Whether this is a buffer of shared memory, or an array or view of one.
pub fn is_shared(object: *mut JSObject) -> bool {
    !object.is_null() && unsafe { JS_GetTypedArraySharedness(object) }
}

/// Copies from memory that other threads may write to.
unsafe fn read_shared(mut from: *const u8, mut to: *mut u8, mut n: usize) {
    while n > 0 {
        let step = if n >= 8 && from.addr() % 8 == 0 {
            let word = (*from.cast::<AtomicU64>()).load(Ordering::Relaxed);
            to.cast::<u64>().write_unaligned(word);
            8
        } else {
            to.write((*from.cast::<AtomicU8>()).load(Ordering::Relaxed));
            1
        };
        (from, to, n) = (from.add(step), to.add(step), n - step);
    }
}

/// Copies to memory that other threads may read and write.
unsafe fn write_shared(mut from: *const u8, mut to: *mut u8, mut n: usize) {
    while n > 0 {
        let step = if n >= 8 && to.addr() % 8 == 0 {
            let word = from.cast::<u64>().read_unaligned();
            (*to.cast::<AtomicU64>()).store(word, Ordering::Relaxed);
            8
        } else {
            (*to.cast::<AtomicU8>()).store(from.read(), Ordering::Relaxed);
            1
        };
        (from, to, n) = (from.add(step), to.add(step), n - step);
    }
}

/// Internal trait used to associate an element type with an underlying representation
/// and various functions required to manipulate typed arrays of that element type.
pub trait TypedArrayElement {
    /// Underlying primitive representation of this element type.
    type Element: Copy;
    /// Unwrap a typed array JS reflector for this element type.
    unsafe fn unwrap_array(obj: *mut JSObject) -> *mut JSObject;
    /// Retrieve the length and data of a typed array's buffer for this element type.
    unsafe fn length_and_data(obj: *mut JSObject) -> Option<NonNull<[Self::Element]>>;
}

/// Internal trait for creating new typed arrays.
pub trait TypedArrayElementCreator: TypedArrayElement {
    /// Create a new typed array.
    fn create_new(cx: &mut JSContext, length: usize) -> *mut JSObject;
    /// Get the data.
    unsafe fn get_data(obj: *mut JSObject) -> *mut Self::Element;
}

macro_rules! typed_array_element {
    ($t: ident,
     $element: ty,
     $unwrap: ident,
     $length_and_data: ident) => {
        /// A kind of typed array.
        pub struct $t;

        impl TypedArrayElement for $t {
            type Element = $element;
            unsafe fn unwrap_array(obj: *mut JSObject) -> *mut JSObject {
                $unwrap(obj)
            }

            unsafe fn length_and_data(obj: *mut JSObject) -> Option<NonNull<[Self::Element]>> {
                let mut len = 0;
                let mut shared = false;
                let mut data = ptr::null_mut();
                $length_and_data(obj, &mut len, &mut shared, &mut data);
                NonNull::new(data).map(|data| NonNull::slice_from_raw_parts(data, len))
            }
        }
    };

    ($t: ident,
     $element: ty,
     $unwrap: ident,
     $length_and_data: ident,
     $create_new: ident,
     $get_data: ident) => {
        typed_array_element!($t, $element, $unwrap, $length_and_data);

        impl TypedArrayElementCreator for $t {
            fn create_new(cx: &mut JSContext, length: usize) -> *mut JSObject {
                unsafe { $create_new(cx, length) }
            }

            unsafe fn get_data(obj: *mut JSObject) -> *mut Self::Element {
                let mut shared = false;
                let data = $get_data(obj, &mut shared, ptr::null_mut());
                assert!(!shared);
                data
            }
        }
    };
}

typed_array_element!(
    Uint8,
    u8,
    UnwrapUint8Array,
    GetUint8ArrayLengthAndData,
    JS_NewUint8Array,
    JS_GetUint8ArrayData
);
typed_array_element!(
    Uint16,
    u16,
    UnwrapUint16Array,
    GetUint16ArrayLengthAndData,
    JS_NewUint16Array,
    JS_GetUint16ArrayData
);
typed_array_element!(
    Uint32,
    u32,
    UnwrapUint32Array,
    GetUint32ArrayLengthAndData,
    JS_NewUint32Array,
    JS_GetUint32ArrayData
);
typed_array_element!(
    Int8,
    i8,
    UnwrapInt8Array,
    GetInt8ArrayLengthAndData,
    JS_NewInt8Array,
    JS_GetInt8ArrayData
);
typed_array_element!(
    Int16,
    i16,
    UnwrapInt16Array,
    GetInt16ArrayLengthAndData,
    JS_NewInt16Array,
    JS_GetInt16ArrayData
);
typed_array_element!(
    Int32,
    i32,
    UnwrapInt32Array,
    GetInt32ArrayLengthAndData,
    JS_NewInt32Array,
    JS_GetInt32ArrayData
);
typed_array_element!(
    Float32,
    f32,
    UnwrapFloat32Array,
    GetFloat32ArrayLengthAndData,
    JS_NewFloat32Array,
    JS_GetFloat32ArrayData
);
typed_array_element!(
    Float64,
    f64,
    UnwrapFloat64Array,
    GetFloat64ArrayLengthAndData,
    JS_NewFloat64Array,
    JS_GetFloat64ArrayData
);
typed_array_element!(
    ClampedU8,
    u8,
    UnwrapUint8ClampedArray,
    GetUint8ClampedArrayLengthAndData,
    JS_NewUint8ClampedArray,
    JS_GetUint8ClampedArrayData
);
typed_array_element!(
    ArrayBufferU8,
    u8,
    unwrap_buffer,
    GetArrayBufferLengthAndData,
    NewArrayBuffer,
    GetArrayBufferData
);
typed_array_element!(
    ArrayBufferViewU8,
    u8,
    UnwrapArrayBufferView,
    GetArrayBufferViewLengthAndData
);

// Default type aliases, uses bare pointer by default, since stack lifetime
// should be the most common scenario
macro_rules! array_alias {
    ($arr: ident, $heap_arr: ident, $elem: ty) => {
        pub type $arr = TypedArray<$elem, *mut JSObject>;
        pub type $heap_arr = TypedArray<$elem, Box<Heap<*mut JSObject>>>;
    };
}

array_alias!(Uint8ClampedArray, HeapUint8ClampedArray, ClampedU8);
array_alias!(Uint8Array, HeapUint8Array, Uint8);
array_alias!(Int8Array, HeapInt8Array, Int8);
array_alias!(Uint16Array, HeapUint16Array, Uint16);
array_alias!(Int16Array, HeapInt16Array, Int16);
array_alias!(Uint32Array, HeapUint32Array, Uint32);
array_alias!(Int32Array, HeapInt32Array, Int32);
array_alias!(Float32Array, HeapFloat32Array, Float32);
array_alias!(Float64Array, HeapFloat64Array, Float64);
array_alias!(ArrayBuffer, HeapArrayBuffer, ArrayBufferU8);
array_alias!(ArrayBufferView, HeapArrayBufferView, ArrayBufferViewU8);

impl<S: JSObjectStorage> TypedArray<ArrayBufferViewU8, S> {
    pub fn get_array_type(&self) -> Type {
        unsafe { JS_GetArrayBufferViewType(self.object.as_raw()) }
    }
}

#[macro_export]
macro_rules! typedarray {
    (&in($cx:expr) $($t:tt)*) => {
        typedarray!(in(unsafe {$cx.raw_cx_no_gc()}) $($t)*);
    };
    (in($cx:expr) let $name:ident : $ty:ident = $init:expr) => {
        let mut __array =
            $crate::typedarray::$ty::from($init).map($crate::rust::CustomAutoRooter::new);

        let $name = __array.as_mut().map(|ok| ok.root($cx));
    };
    (in($cx:expr) let mut $name:ident : $ty:ident = $init:expr) => {
        let mut __array =
            $crate::typedarray::$ty::from($init).map($crate::rust::CustomAutoRooter::new);

        let mut $name = __array.as_mut().map(|ok| ok.root($cx));
    };
}
