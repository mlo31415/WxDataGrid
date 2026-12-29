from __future__ import annotations
from typing import Callable, Self
from dataclasses import dataclass
from enum import Enum

import wx
import wx.grid

from HelpersPackage import IsInt, IsNumeric, ListBlockMove
from WxHelpers import MessageBoxInput
from FanzineDateTime import FanzineDateRange, FanzineDate


# Is this cell editable
class IsEditable(Enum):
    Yes=1
    No=2
    Maybe=3     # Not editable by default, but can be made editable



#================================================================
# A class containing the definition of a single column
class ColDefinition:
    def __init__(self, Name: str="", Width: int=100, Type: str="str", IsEditable: IsEditable=IsEditable.Yes, Preferred: str="") -> None:
        self.Name=Name
        self.Width=Width
        self.Type=Type       # Empty is string, others are  "int", "date range",  "date", "year", "month", "day", and "required str"
        self.IsEditable=IsEditable
        self._preferred=Preferred

    def __hash__(self) -> int:
        return hash(self.Name)+hash(self.Width)+hash(self.Type)+hash(self.IsEditable)+hash(self._preferred)
    def Signature(self) -> int:
        return self.__hash__()

    def Copy(self) -> ColDefinition:
        return ColDefinition(self.Name, self.Width, self.Type, self.IsEditable, self._preferred)

    @property
    def Preferred(self) -> str:
        if self._preferred != "":
            return self._preferred
        return self.Name
    @Preferred.setter
    def Preferred(self, val: str) -> None:
        self._preferred=val


#================================================================
# A class to store and manage a list of column definitions for a grid
class ColDefinitionsList:
    def __init__(self, coldefs: ColDefinition | list[ColDefinition]) -> None:
        if isinstance(coldefs, list):
            self.List: list[ColDefinition]=coldefs
        else:
            self.List=[coldefs]

    # --------------------------
    # Implement 'in' as in "name" in ColDefinitionsList
    def __contains__(self, val: str) -> bool:       
        return any([x.Name.lower() == val.lower() or x._preferred.lower() == val.lower() for x in self.List])


    def __hash__(self) -> int:
        return sum([hash(x)*(i+1) for i, x in enumerate(self.List)])
    def Signature(self) -> int:
        return self.__hash__()


    #--------------------------
    # Look up the index of a ColDefinition by name
    # Return -1 if missing
    def __index__(self, val: str) -> int:
        if val not in self:
            return -1

        return self.index(val)

    # --------------------------
    def index(self, val: str) -> int:       
        if val not in self: # Calls __contains__
            raise IndexError(f"ColDefinitionsList.index({val}) not found.")
        return [x.Name.lower() == val.lower() or x._preferred.lower() == val.lower() for x in self.List].index(True)

    # --------------------------
    # Index can be a name or a list index
    def __getitem__(self, index: str|int|slice|None) -> ColDefinition|ColDefinitionsList:
        if index is None:
            raise KeyError("ColDefinitionsList index cannot be None.")
        if isinstance(index, str):     # The name of the column
            if index not in self: # Calls __contains__
                return ColDefinition(Name=index)
            return [x for x in self.List if x.Name == index or x._preferred == index][0]
        if isinstance(index, int):
            return self.List[index]
        if isinstance(index, slice):
            return ColDefinitionsList(self.List[index])
        raise KeyError("ColDefinitionsList index cannot be whatever unexpected thing it was.")

    #--------------------------
    def __delitem__(self, index: str|int|slice) -> None:
        if type(index) is str:      # The name of the column
            if index in self: # Calls __contains__
                i=self.index(index)
                del self.List[i]
                return None
            raise IndexError(f"ColDefinitionsList.__delitem__({index}) not found.")

        if isinstance(index, int):      # The index of the column
            del self.List[index]
            return None

        if isinstance(index, slice):
            del self.List[index]
            return None

        raise KeyError(f"ColDefinitionsList.__delitem__({index}) illegal index.")

    #--------------------------
    def __setitem__(self, index: str|int|slice, value: ColDefinition) -> None:
        if isinstance(index, str):      # The name of the column
            if index in self: # Calls __contains__
                i=self.index(index)
                self.List[i]=value
                return None

            if value.Name == "":
                value.Name=index

            if value.Name != index:
                raise ValueError(f"ColDefinitionsList.__setitem__({index}, {value}) name mismatch.")

            self.List.append(value)
            return None

        if isinstance(index, int):      # The index of the column
            self.List[index]=value
            return

        if isinstance(index, slice):
            if index.step != 0:
                raise Exception(f"ColDefinitionsList.__setitem__() called with slice with non-zero step.")
            self.List=self.List[index.start:index.stop]+[value]+self.List[index.stop:]
            return None

        raise KeyError(f"ColDefinitionsList,__setitem__({index}) illegal index.")


    def __len__(self) -> int:       
        return len(self.List)

    def append(self, val: ColDefinition | ColDefinitionsList) -> None:
        if isinstance(val, ColDefinition):
            self.List.append(val)
        elif isinstance(val, ColDefinitionsList):
            self.List.extend(val.List)
        else:
            raise Exception(f"ColDefinitionsList.append({val}) only accepts ColDefinition or ColDefinitionsList.")


    def __add__(self, val: ColDefinitionsList) -> ColDefinitionsList:
        return ColDefinitionsList(self.List+val.List)

    def __iter__(self) -> Self:
        self._it=0
        return self

    def __next__(self) -> ColDefinition:
        if self._it == len(self.List):
            raise StopIteration
        val=self.List[self._it]
        self._it+=1
        return val


#================================================================
# Some useful colors
@dataclass(frozen=True)
class Color:
     # Define some RGB color constants
     LabelGray=wx.Colour(230, 230, 230)
     Pink=wx.Colour(255, 230, 230)
     LightGreen=wx.Colour(240, 255, 240)
     LightBlue=wx.Colour(240, 230, 255)
     Blue=wx.Colour(100, 100, 255)
     LightGray=wx.Colour(242, 242, 242)
     White=wx.Colour(255, 255, 255)
     Black=wx.Colour(0, 0, 0)


#================================================================
# A class to store and restore a selection in the grid
# wx keeps every selection -- whole rows and columns, blocks, single cells -- as blocks; its selected rows, columns and
# cells are other views of those same blocks. So only the blocks are kept, each once. (Restoring the cells and rows as well
# put each selection back two or three times, so it doubled with every grid refresh: after a dozen keystrokes in FE's
# search box, one selected cell was 4,096 blocks and a refresh took 9 s. Edie, 2026-10-19.)
class Selection:
    def __init__(self, grid: wx.grid.Grid):
        self.selectedBlocks: list[tuple[int, int, int, int]]=list(dict.fromkeys(
            (b.TopRow, b.LeftCol, b.BottomRow, b.RightCol) for b in grid.GetSelectedBlocks()))     # (top, left, bottom, right)


    # Blocks now partly past the end of the grid are cut short, and ones wholly past it dropped: selecting a row the grid
    # no longer has makes wx fail an assertion ("GetRowPos(): invalid row index") when it next draws the grid.
    def Restore(self, grid: wx.grid.Grid):      # Selection
        grid.ClearSelection()
        nrows, ncols=grid.GetNumberRows(), grid.GetNumberCols()
        for top, left, bottom, right in self.selectedBlocks:
            if top >= nrows or left >= ncols:
                continue
            grid.SelectBlock(top, left, min(bottom, nrows-1), min(right, ncols-1), addToSelected=True)


    def Print(self, label: str):      # Selection
        for top, left, bottom, right in self.selectedBlocks:
            print(f"{label}: selected block(({top}, {left}), ({bottom}, {right}))")


#================================================================
# An abstract class defining the columns of one row of the GridDataSource
class GridDataRowClass:

    # Note that *all* signature calculation takes place in the external code on the Datasource and not on the wx grid.
    def Signature(self) -> int:
        raise NotImplementedError ("GridDataRowClass.Signature needs to be implemented in derived class.")

    # Get or set a value by name or column number in the grid
    def __getitem__(self, index: int|slice) -> str:
        raise NotImplementedError ("GridDataRowClass.__getitem__ needs to be implemented in derived class.")

    def __setitem__(self, index: str|int|slice, value: str|int|bool) -> None:
        raise NotImplementedError ("GridDataRowClass.__setitem__ needs to be implemented in derived class.")

    @property
    def IsLinkRow(self) -> bool:     
        return False    # This must be overridden in the derived class if it is possible for a row to be a link
    @IsLinkRow.setter
    def IsLinkRow(self, val) -> None:
        raise NotImplementedError ("GridDataRowClass.IsLinkRow setter needs to be implemented in derived class.")   # This can only be defined int he derived class

    @property
    def IsTextRow(self) -> bool:
        return False    # This must be overridden in the derived class if it is possible for a row to be text

    @property
    def IsEmptyRow(self) -> bool:
        raise NotImplementedError (f"GridDataRowClass.IsEmptyRow() should never be called.")

    @property
    # Override if column deletion is possible. This defaults to True and needs to be overridden only if some columns are not deletable
    def CanDeleteColumns(self) -> bool:
        return True

    # This *must* be implemented in the derived class because the data is so various no default is possible.
    def DelCol(self, icol) -> None:
        raise NotImplementedError ("GridDataRowClass.DelCol() needs to be implemented in derived class.")

    # This needs to be implemented only if the datasource allows the addition of new columns
    def append(self, val):
        raise NotImplementedError ("GridDataRowClass.append() needs to be implemented in derived class.")


#================================================================
# An abstract class which defines the structure of a data source for the Grid class
class GridDataSource():

    def __init__(self):     # GridDataSource() abstract class
        self._colDefs: ColDefinitionsList=ColDefinitionsList([])
        self._allowCellEdits: list[tuple[int, int]]=[]     # A list of cells where editing has been permitted by overriding an IsEditable.Maybe for the col
        self._gridDataRowClass: type[GridDataRowClass]|None=None
        # self.Rows must be supplied by the derived class


    @property
    def Element(self) -> type[GridDataRowClass]:     # GridDataSource() abstract class
        return self._gridDataRowClass

    @property
    def ColDefs(self) -> ColDefinitionsList:     # GridDataSource() abstract class
        return self._colDefs
    @ColDefs.setter
    def ColDefs(self, cds: ColDefinitionsList):     # GridDataSource() abstract class
        self._colDefs=cds

    @property
    def ColHeaders(self) -> list[str]:     # GridDataSource() abstract class
        return [l.Name for l in self.ColDefs]

    @property
    def AllowCellEdits(self) -> list[tuple[int, int]]:     # GridDataSource() abstract class
        return self._allowCellEdits
    @AllowCellEdits.setter
    def AllowCellEdits(self, val: list[tuple[int, int]]) -> None:     # GridDataSource() abstract class
        self._allowCellEdits=val

    @property
    def TextAndHrefCols(self) -> tuple[int, int]:
        raise AttributeError("GridDataSource.TextAndHrefCols getter should never be called.")

    @property
    def NumCols(self) -> int:     # GridDataSource() abstract class
        return len(self.ColDefs)

    @property
    def NumRows(self) -> int:
        raise NotImplementedError ("GridDataSource.NumRows base class NumRows should never be called.")

    def __getitem__(self, index: int) -> GridDataRowClass:
        raise NotImplementedError ("GridDataSource.__getitem__ base class __getitem__ should never be called.")

    def __setitem__(self, index: int, val: GridDataRowClass) -> None:
        raise NotImplementedError ("GridDataSource.__setitem__ base class __setitem__ should never be called.")

    @property
    def Rows(self) -> list[GridDataRowClass]:     # Types of list elements need to be undefined since we don't know what they will be.
        raise NotImplementedError ("GridDataSource.Rows base class Rows getter should never be called.")
    @Rows.setter
    def Rows(self, rows: list[GridDataRowClass]) -> None:
        raise NotImplementedError ("GridDataSource.Rows base class Rows setter should never be called.")

    def AppendEmptyRows(self, num: int = 1) -> list:
        self.InsertEmptyRows(self.NumRows, num)
        return self.Rows[self.NumRows-num:]     # Return the list of newly-added rows

    def InsertEmptyRows(self, insertat: int, num: int=1) -> None:
        raise NotImplementedError ("GridDataSource.InsertEmptyRows base class InsertEmptyRows should never be called.")

    @property
    def CanAddColumns(self) -> bool:
        return False            # Override this if adding columns is allowed

    @property
    def CanEditColumnHeaders(self) -> bool:
        return False            # Override this if editing the column headers is allowed

    @property
    def CanMoveColumns(self) -> bool:
        return True             # Override if columns can't be moved


    # Fnd the index of a possible header in the column header. -1 in not found
    def ColHeaderIndex(self, s: str, CaseSensitive=False) -> int:
        if CaseSensitive:
            if s in self.ColHeaders:
                return self.ColHeaders.index(s)
        else:
            temp=[header.lower() for header in self.ColHeaders]
            if s.lower() in temp:
                return temp.index(s.lower())
        return -1


    # Insert a new column header.  NOTE: This does not insert the column in the data
    # An index of -1 appends
    def InsertColumnHeader(self, index: int, cdef: str|ColDefinition) -> None:
        if isinstance(cdef, str) :
            cdef=ColDefinition(cdef)
        c=ColDefinitionsList([cdef])
        if index >= 0:
            self._colDefs=self._colDefs[:index]+c+self._colDefs[index:]
        else:
            self._colDefs=self._colDefs+c


    # Insert a new column including empty cells in the data.
    # An index of -1 appends
    def InsertColumn(self, index: int, cdef: str|ColDefinition) -> None:
        raise Exception("GridDataSource.InsertColumn is deprecated -- use InsertColumn2() instead.")
        # The old code was wrong and dropped overwrote cell[index].  Anything that calls this needs to be fixed and then to call InsertColumn2()
    def InsertColumn2(self, index: int, cdef: str | ColDefinition) -> None:
        self.InsertColumnHeader(index, cdef)

        if index == -1:
            for row in self.Rows:
                row.append("")
            return

        for row in self.Rows:
            row.Cells=row.Cells[:index]+[""]+row.Cells[index:]


    def DeleteColumn(self, index: int) -> None:
        self._colDefs=self._colDefs[:index]+self._colDefs[index+1:]
        for row in self.Rows:
            row.Cells=row.Cells[:index]+row.Cells[index+1:]


    def MoveColumns(self, index: int, num: int, targetIndex: int) -> None:
        assert targetIndex < self.NumCols and targetIndex >= 0

        self._colDefs.List=ListBlockMove(self._colDefs.List, index, num, targetIndex)
        self._allowCellEdits=ListBlockMove(self._allowCellEdits, index, num, targetIndex)
        for row in self.Rows:
            row.Cells=ListBlockMove(row.Cells, index, num, targetIndex)


    # Take a box of cols/col indexes such as used in a selection: (top, left, bottom, right)
    # and limit it to the rows and columns actually currently defined
    def LimitBoxToActuals(self, box: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        top, left, bottom, right=box
        if top < 0:
            top=0
        if bottom > self.NumRows-1:
            bottom=self.NumRows-1
        if right < 0:
            right=0
        if left > self.NumCols-1:
            left=self.NumCols-1
        return top, left, bottom, right

    @property
    def SpecialTextColor(self) -> Color|None:
        return None
    @SpecialTextColor.setter
    def SpecialTextColor(self, val: Color|None) -> None:
        return


################################################################################
# The grid's text editor: the stock single-line editor, kept inside the visible part of the grid window.
# The stock editor is as wide as its cell, so for a wide cell (e.g. a text row merged across every column)
# its right end lies off-screen: the caret walks out of view and the control never scrolls, since it thinks
# it has room. Clipped to what's visible, the native control scrolls its own text as the caret moves.
# Editing opened with F2/double-click puts the caret at the start, so the start of the text is what's seen;
# editing opened by typing a character still replaces the whole value, as before.
class ClippedTextEditor(wx.grid.GridCellTextEditor):
    def __init__(self):
        super().__init__()
        self._gridWindow: wx.Window|None=None

    def Create(self, parent, id, evtHandler):
        super().Create(parent, id, evtHandler)
        self._gridWindow=parent     # the editor's parent is the grid window: its client area is what's visible

    def SetSize(self, rect):
        if self._gridWindow is not None:
            width=self._gridWindow.GetClientSize().width
            left=max(rect.x, 0)
            right=min(rect.x+rect.width, width)
            if right > left:
                rect=wx.Rect(left, rect.y, right-left, rect.height)
        super().SetSize(rect)

    def BeginEdit(self, row, col, grid):
        super().BeginEdit(row, col, grid)
        self.GetControl().SetInsertionPoint(0)      # caret (and view) at the start; drops the stock select-all

    # Editing was opened by a keystroke: apply that key. (Done here because, for a Python subclass, the stock
    # StartingKey does not insert the character.) Mirrors wxGridCellTextEditor::StartingKey, except that a
    # printable key replaces the whole value explicitly, since BeginEdit dropped the select-all.
    def StartingKey(self, event):
        tc=self.GetControl()
        ch=event.GetUnicodeKey()
        if ch != wx.WXK_NONE:
            isPrintable=True
        else:
            ch=event.GetKeyCode()
            isPrintable=wx.WXK_SPACE <= ch < wx.WXK_START
        if ch == wx.WXK_DELETE:
            tc.Remove(0, 1)
        elif ch == wx.WXK_BACK:
            pos=tc.GetLastPosition()
            tc.Remove(pos-1, pos)
        elif isPrintable:
            tc.SetValue(chr(ch))
            tc.SetInsertionPointEnd()

    def Clone(self):
        return ClippedTextEditor()


################################################################################
class DataGrid():

    def __init__(self, grid: wx.grid.Grid, ColorSingleCellByValue: Callable[[int, int], None]|None=None):
        self._grid: wx.grid.Grid=grid

        # Turn off "overlay selection", new in wxWidgets 3.3 (wxPython 4.3). It redraws the selection as a
        # translucent overlay AND paints the selected cells' column/row headers in the system accent colour
        # (bright blue on Windows) -- distracting, and a change from how these grids looked before the wx 4.3
        # upgrade. Disabling it restores the classic selection drawing with no header highlight. (Note:
        # SetUseNativeColLabels is unrelated and does NOT affect this.) Harmless if the method is unavailable.
        try:
            self._grid.DisableOverlaySelection()
        except Exception:
            pass

        # Edit text in place, clipped to the visible grid so long values scroll within the editor (see ClippedTextEditor).
        self._grid.SetDefaultEditor(ClippedTextEditor())

        self._datasource: GridDataSource=GridDataSource()
        self.clipboard=None         # The grid's clipboard
        self.cntlDown: bool=False         # There's no cntl-key currently down
        self.clickedColumn: int|None=None
        self.clickedRow: int|None=None
        self.clickType: str|None=None
        self._colorSingleCellByValue=ColorSingleCellByValue


    # --------------------------------------------------------
    # Mark a cell as editable
    def AllowCellEdit(self, irow: int, icol: int) -> None:       
        # Append this cell to the list of cells which are editable in spite of their default editability
        self._datasource.AllowCellEdits.append((irow, icol))
        # If necessary, append some empty lines to make this row a real row,
        if irow >= self.NumRows:
            self._grid.AppendRows(irow-self.NumRows+1)


    # --------------------------------------------------------
    # Make text lines to be merged and editable
    # N.b., this may not actually be used anywhere and, hence, may not be tested
    def MakeTextLinesEditable(self) -> None:       
        for irow, row in enumerate(self._datasource.Rows):
            if row.IsTextRow or row.IsLinkRow:
                for icol, ch in enumerate(self._datasource.ColDefs):
                    if ch.IsEditable == IsEditable.Maybe:
                        self.AllowCellEdit(irow, icol)



    # --------------------------------------------------------
    @property
    def NumCols(self) -> int:       
        return self._grid.NumberCols
    @NumCols.setter
    # Note that this actually changes the number of columns in the grid by adding or deleting from the end
    # It does not change the ColDefs
    def NumCols(self, nCols: int) -> None:       
        if self._grid.NumberCols == nCols:
            return
        if self._grid.NumberCols > nCols:
            self._grid.DeleteCols(nCols, self._grid.NumberCols-nCols)
        else:
            self._grid.AppendCols(nCols-self._grid.NumberCols)

    # --------------------------------------------------------
    @property
    def NumRows(self) -> int:       
        return self._grid.NumberRows

    # --------------------------------------------------------
    @property
    def Datasource(self) -> GridDataSource:        
        return self._datasource
    @Datasource.setter
    def Datasource(self, val: GridDataSource):
        self._datasource=val

    # --------------------------------------------------------
    @property
    def Grid(self) -> wx.grid.Grid:
        return self._grid

    # --------------------------------------------------------
    def AppendRows(self, nrows: int) -> None:
        self.ExpandGridToInclude(nrows)
        #self.ExpandDataSourceToInclude(self.NumRows+nrows)

    # --------------------------------------------------------
    # Insert one or more empty rows in the data source.
    # Then refresh the grid
    def InsertEmptyRows(self, irow: int, nrows: int) -> None:       
        self.Datasource.InsertEmptyRows(irow, nrows)    # Insert the requisite number of rows at irow

        # Now update the editable status of non-editable columns
        # All cols numbers >= irow are incremented by nrows
        for i, (row, col) in enumerate(self._datasource.AllowCellEdits):
            if row >= irow:
                self.Datasource.AllowCellEdits[i]=(row+nrows, col)

        self.RefreshWxGridFromDatasource()

    # --------------------------------------------------------
    def DeleteRows(self, irow: int, numrows: int=1) -> None:
        if irow >= self.Datasource.NumRows:
            return

        numrows=min(numrows, self.Datasource.NumRows-irow)  # If the request goes beyond the end of the data, ignore the extras
        del self.Datasource.Rows[irow:irow+numrows]

        # We also need to drop entries in AllowCellEdits which refer to these cols and adjust the indexes of ones referring to all later rows
        for index, (i, j) in enumerate(self.Datasource.AllowCellEdits):
            if i >= irow:
                if i < irow+numrows:
                    # Mark it for deletion
                    self.Datasource.AllowCellEdits[index]=(-1, -1)  # We tag them rather than deleting them so we don't mess up the enumerate loop
                else:
                    # Update it to the new cols indexing scheme
                    self.Datasource.AllowCellEdits[index]=(i-numrows, j)
        self.Datasource.AllowCellEdits=[x for x in self.Datasource.AllowCellEdits if x[0] != -1]  # Get rid of the tagged entries


    # Scroll so as to make as many as possible of the rows visible
    def MakeRowsVisible(self, rows: list[int]) -> None:        
        # Find the bounding rows
        low=min(rows)
        high=max(rows)

        # If either is not visible, make it visible
        # Note that this can't deal with the too many rows for the window case
        if not self._grid.IsVisible(low, 1):
            self._grid.MakeCellVisible(low, 1)
        if not self._grid.IsVisible(high, 1):
            self._grid.MakeCellVisible(high, 1)


    # --------------------------------------------------------
    def AppendEmptyCols(self, ncols: int) -> None:       
        self._grid.AppendCols(ncols)


    # --------------------------------------------------------
    def SetColHeaders(self, coldefs: ColDefinitionsList) -> None:       
        # If necessary, change the grid to match the ColDefs
        self.NumCols=len(coldefs)

        # Add the column headers
        for i, cd in enumerate(coldefs):
            self._grid.SetColLabelValue(i, cd.Preferred)

    # --------------------------------------------------------
    def AutoSizeColumns(self) -> None:
        self._grid.AutoSizeColumns()
        if len(self._datasource.ColDefs) == self._grid.NumberCols-1:
            iCol=0
            for cd in self._datasource.ColDefs:
                w=self._grid.GetColSize(iCol)
                if w < cd.Width:
                    self._grid.SetColSize(iCol, cd.Width)
                iCol+=1

    # --------------------------------------------------------
    def SetCellBackgroundColor(self, irow: int, icol: int, color) -> None:
        self._grid.SetCellBackgroundColour(irow, icol, color)

    # --------------------------------------------------------
    # Row, col are Grid coordinates
    def ColorSingleCellByValue(self, irow: int, icol: int) -> None:       
        # Start by setting color to white
        self.SetCellBackgroundColor(irow, icol, Color.White)

        # Deal with col overflow
        if icol >= len(self._datasource.ColDefs):
            return

        if irow >= self.Datasource.NumRows:
            # These are trailing rows and should get default formatting
            # Row overflow is permitted and extra rows (rows in the grid, but not in the datasource) are colored generically
            self._grid.SetCellSize(irow, icol, 1, 1)  # Eliminate any spans
            self._grid.SetCellFont(irow, icol, self._grid.GetCellFont(irow, icol).GetBaseFont())
            if self._datasource.ColDefs[icol].IsEditable == IsEditable.No or self._datasource.ColDefs[icol].IsEditable == IsEditable.Maybe:
                self.SetCellBackgroundColor(irow, icol, Color.LightGray)
            return

        # We're now in a col that includes data
        # First turn off any special formatting
        self._grid.SetCellFont(irow, icol, self._grid.GetCellFont(irow, icol).GetBaseFont())
        self.SetCellBackgroundColor(irow, icol, Color.White)
        self._grid.SetCellTextColour(irow, icol, Color.Black)

        # If the col is a text col and if there's a special text color
        # The special text color can be a color, which we then use to color the text or
        # It can be anything else, in which case we BOLD the text.
        if irow < self._datasource.NumRows and self._datasource.Rows[irow].IsTextRow:
            if self._datasource.SpecialTextColor is not None:
                self.SetCellBackgroundColor(irow, icol, self._datasource.SpecialTextColor)
            else:
                self._grid.SetCellFont(irow, icol, self._grid.GetCellFont(irow, icol).Bold())

        # If the col is a link col give it the look of a link
        elif irow < self._datasource.NumRows and self._datasource.Rows[irow].IsLinkRow:
            _, hrefcol=self.Datasource.TextAndHrefCols
            # Is there a "Display Name" column?
            self._grid.SetCellFont(irow, hrefcol, self._grid.GetCellFont(irow, icol).Underlined())

        # If the column is not editable, color it light gray regardless of its value
        elif self._datasource.ColDefs[icol].IsEditable == IsEditable.No:
            self.SetCellBackgroundColor(irow, icol, Color.LightGray)

        elif self._datasource.ColDefs[icol].IsEditable == IsEditable.Maybe and (irow, icol) not in self._datasource.AllowCellEdits:
            self.SetCellBackgroundColor(irow, icol, Color.LightGray)

        else:
            # If it *is* editable or potentially editable, then color it according to its value
            # We skip testing for "str"-type columns since anything at all is OK in a str column
            if not self._datasource.Rows[irow].IsEmptyRow:  # Don't bother filling in colors in completely empty rows
                val=self._grid.GetCellValue(irow, icol)
                if val is not None:
                    if self._datasource.ColDefs[icol].Type == "int" or self._datasource.ColDefs[icol].Type == "day" or self._datasource.ColDefs[icol].Type == "year":
                        if val != "" and not IsInt(val):
                            self.SetCellBackgroundColor(irow, icol, Color.Pink)
                    if self._datasource.ColDefs[icol].Type == "float":
                        if val != "" and not IsNumeric(val):
                            self.SetCellBackgroundColor(irow, icol, Color.Pink)
                    elif self._datasource.ColDefs[icol].Type == "year":             # Year number is out of plausible range
                        if IsInt(val) and (int(val) < 1926 or int(val) > 2050):
                            self.SetCellBackgroundColor(irow, icol, Color.Pink)
                    elif self._datasource.ColDefs[icol].Type == "day":             # Day number is out of plausible range
                        if IsInt(val) and (int(val) < 1 or int(val) > 31):
                            self.SetCellBackgroundColor(irow, icol, Color.Pink)
                    elif self._datasource.ColDefs[icol].Type == "month":             # Month number is out of plausible range or month name is not recognized
                        if IsInt(val):
                            if int(val) < 1 or int(val) > 12:
                                self.SetCellBackgroundColor(irow, icol, Color.Pink)
                        else:
                            lowermonths=["", "jan", "january", "feb", "february", "mar", "march", "apr",
                                    "april", "may", "jun", "june", "jul", "july", "aug", "august",
                                    "sep", "sept", "september", "oct", "october", "nov", "november",
                                    "dec", "december", "fal", "fall", "autumn", "win", "winter", "spr", "spring", "sum", "summer"]
                            if val.lower().strip() not in lowermonths:
                                self.SetCellBackgroundColor(irow, icol, Color.Pink)


                    elif self._datasource.ColDefs[icol].Type == "date range":
                        if val is not None and val != "" and FanzineDateRange().Match(val).IsEmpty():
                            self.SetCellBackgroundColor(irow, icol, Color.Pink)
                    elif self._datasource.ColDefs[icol].Type == "date":
                        if val is not None and val != "" and FanzineDate().Match(val).IsEmpty():
                            self.SetCellBackgroundColor(irow, icol, Color.Pink)
                    elif self._datasource.ColDefs[icol].Type == "required str":
                        if val is None or len(val) == 0:
                            self.SetCellBackgroundColor(irow, icol, Color.Pink)

        # Special handling for URLs: we add an underline and paint the text blue
        if self._datasource.ColDefs[icol].Type == "url" and not self._datasource.Rows[irow].IsTextRow:
            val=self._grid.GetCellValue(irow, icol)
            font=self._grid.GetCellFont(irow, icol)
            if val is not None and val != "": # and self._datasource.Rows[irow].URL:
                self._grid.SetCellTextColour(irow, icol, Color.Blue)
                font.MakeUnderlined()
                self._grid.SetCellFont(irow, icol, font)
            else:
                # self._grid.SetCellTextColour(irow, icol, Color.Blue)
                font.SetUnderlined(False)
                self._grid.SetCellFont(irow, icol, font)

        # Finally, if an override was specified, give it a call
        if callable(self._colorSingleCellByValue):
            self._colorSingleCellByValue(icol, irow)



    # --------------------------------------------------------
    # Note that not specifying any of the arguments recolors everything
    # Rows are inclusive (I.e., StartRow=1 and EndRow=2 colors both rows 1 and 2.
    def ColorCellsByValue(self, StartRow: int=-1, EndRow: int=-1, StartCol: int=-1, EndCol: int=-1):
        # Analyze the data and highlight cells where the data type doesn't match the type specified by ColHeaders.  (E.g., Volume='August', Month='17', year='20')
        if StartRow == -1:
            StartRow=0
        if EndRow == -1:
            EndRow=self._grid.NumberRows-1
        if StartCol == -1:
            StartCol=0
        if EndCol == -1:
            EndCol=self._grid.NumberCols-1

        # Batch the cell updates so the grid repaints once at the end instead of per-cell
        self._grid.Freeze()
        self._grid.BeginBatch()
        try:
            for iRow in range(StartRow, EndRow+1):
                for iCol in range(StartCol, EndCol+1):
                    self.ColorSingleCellByValue(iRow, iCol)
        finally:
            try:
                self._grid.EndBatch()
            finally:
                self._grid.Thaw()       # (Even if EndBatch raised, as wx's assertions do: see RefreshWxGridFromDatasource)

    # --------------------------------------------------------
    def GetSelectedRowRange(self) -> tuple[int, int]|None:       
        rows=self._grid.GetSelectedRows()
        sel=self._grid.GetSelectionBlockTopLeft()
        if len(sel) > 0:
            rows.append(sel[0][0])
        sel=self._grid.GetSelectionBlockBottomRight()
        if len(sel) > 0:
            rows.append(sel[0][0])
        for cell in self._grid.GetSelectedCells():
            rows.append(cell[0])

        if len(rows) > 0:
            return min(rows), max(rows)

        return None

    # ------------------
    def RefreshWxGridFromDatasource(self, RetainSelection: bool=True, StartRow: int=-1, EndRow: int=-1, StartCol: int=-1, EndCol: int=-1, RetainCursorPos: bool=True):       
        #Log("RefreshWxGridFromDatasource entered")
        selection=Selection(self._grid)

        cursrow=self._grid.GetGridCursorRow()
        curscol=self._grid.GetGridCursorCol()

        # When both StartRow and EndRow != -1 or both StartCol and EndCol != -1, we want only a portion of the grid to be redisplayed.
        # We are saying:
        #   (1) that only the StartRow to EndRow rows may have changed and
        #   (2) That the number of rows is unchanged
        #   (3) We do not need to change ths state of scrolling
        #   (4) We do not need to change the column headers or the column widths
        # This will most typically be used for moving a small block of rows up or down one row
        if StartRow != -1 and EndRow != -1 and StartRow <= EndRow and StartCol != -1 and EndCol != -1 and StartCol <= EndCol:
            # Reload the cells
            for irow in range(StartRow, EndRow+1):
                for icol in range(StartCol, EndCol+1):
                    self.ReloadCell(irow, icol)
            self.ColorCellsByValue(StartRow=StartRow, EndRow=EndRow, StartCol=StartCol, EndCol=EndCol)
            self.SetColHeaders(self._datasource.ColDefs)
            return

        if StartRow != -1 and EndRow != -1 and StartRow <= EndRow and StartCol == -1 and EndCol == -1:
            # Reload the cells
            #Log("RefreshWxGridFromDatasource ReloadRows started")
            for irow in range(StartRow, EndRow+1):
                self.ReloadRow(irow)
            self.ColorCellsByValue(StartRow=StartRow, EndRow=EndRow)
            #Log("RefreshWxGridFromDatasource ReloadRows ended")
            return

        # Likewise for columns
        if StartCol != -1 and EndCol != -1 and StartCol <= EndCol and StartRow == -1 and EndRow == -1:
            # Reload the cells
            for irow in range(self.Datasource.NumRows):
                for icol in range(StartCol, EndCol+1):
                    self.ReloadCell(irow, icol)
            self.ColorCellsByValue(StartCol=StartCol, EndCol=EndCol)
            self.SetColHeaders(self._datasource.ColDefs)
            return

        #Log("RefreshWxGridFromDatasource stage #1")
        # Record the visible lines so we can make them visible again later
        visibleRows=[]
        if self._grid.NumberCols > 0:
            visibleRows=[i for i in range(self._grid.NumberRows) if self._grid.IsVisible(i, 0, wholeCellVisible=True)]

        scroll=self._grid.ScrollLineX

        # Batch the whole rebuild so the grid repaints once at the end rather than per operation
        self._grid.Freeze()
        self._grid.BeginBatch()
        try:
            self._grid.ClearGrid()
            if self._grid.NumberRows > 0:
                self._grid.DeleteRows(0, self._grid.NumberRows)
            #Log("RefreshWxGridFromDatasource stage #2")
            self.SetColHeaders(self._datasource.ColDefs)
            # Put in the requisite rows plus 5 spares
            self._grid.AppendRows(self._datasource.NumRows+12)
            #Log("RefreshWxGridFromDatasource stage #4")
            # Fill in the cells
            for irow in range(self._datasource.NumRows):
                self.ReloadRow(irow)
            #Log("RefreshWxGridFromDatasource stage #5")

            self.ColorCellsByValue()
            self.AutoSizeColumns()
            #self._grid.AutoSize()
            #Log("RefreshWxGridFromDatasource stage #6")

            if RetainCursorPos:
                self._grid.SetGridCursor(cursrow, curscol)

            if RetainSelection:
                selection.Restore(self._grid)
                # Make the lines which were visible before we messed with things visible again
                if visibleRows:
                    self._grid.MakeCellVisible(min(visibleRows), 0)
                    self._grid.MakeCellVisible(max(visibleRows), 0)
        finally:
            # Always end the batch and thaw, even if something above (or EndBatch itself) raised: otherwise the grid is
            # left frozen, never repaints again, and the program looks hung until it's restarted
            try:
                self._grid.EndBatch()
            finally:
                self._grid.Thaw()
        #Log("RefreshWxGridFromDatasource Done")



    #--------------------------------------------------
    # Reload a specific row
    def ReloadRow(self, irow):

        if self._datasource.Rows[irow].IsTextRow:
            self._grid.SetCellSize(irow, 0, 1, self.NumCols)  # Make text rows all one cell

        # elif self._datasource.Rows[irow].IsLinkRow:  # If a grid allows IsLinkRow to be set, its Datasource must have a column labelled "Display Name"
        #     textcol, hrefcol=self.Datasource.TextAndHrefCols
        #     # Is there a "Display Name" column?
        #     if "Display Name" in self.Datasource.ColDefs:
        #         colnum=self._datasource.ColHeaders.index("Display Name")
        #         # self._grid.SetCellSize(irow, icol, numrows, numcols)
        #         if colnum > 0:
        #             self._grid.SetCellSize(irow, 0, 1, colnum)  # Merge all the cells up to the display name column
        #         if colnum < self.NumCols-1:
        #             self._grid.SetCellSize(irow, colnum, 1, self.NumCols-colnum)  # Merge the rest the cells into a second column
        #     else:
        #         self._grid.SetCellSize(irow, 0, 1, self.NumCols)  # Make text rows all one cell
        else:
            self._grid.SetCellSize(irow, 0, 1, 1)  # Set as normal unspanned cell



        # Fill in the cell values
        for icol in range(len(self._datasource.ColDefs)):
            val=self._datasource[irow][icol]
            if val is None:
                val=""
            else:
                val=str(val)
            self._grid.SetCellValue(irow, icol, val)


    #--------------------------------------------------
    # Reload a specific cell
    def ReloadCell(self, irow, icol):

        # # In some cases ands entire row must be reset
        # if self._datasource.Rows[irow].IsTextRow and icol == 0:
        #     self._grid.SetCellSize(irow, icol, 1, self.NumCols)  # Make text rows all one cell
        #
        # elif self._datasource.Rows[irow].IsLinkRow:  # If a grid allows IsLinkRow to be set, its Datasource must have a column labelled "Display Name"
        #     # Locate the "Display Name" column
        #     if not "Display Name" in self._datasource.ColHeaders:
        #         assert False  # This should never happen
        #     colnum=self._datasource.ColHeaders.index("Display Name")
        #     self._grid.SetCellSize(irow, 0, 1, colnum)  # Merge all the cells up to the display name column
        #     self._grid.SetCellSize(irow, colnum, 1, self.NumCols-colnum)  # Merge the rest the cells into a second column
        #
        # else:
        #     self._grid.SetCellSize(irow, 0, 1, 1)  # Set as normal unspanned cell

        val=self._datasource[irow][icol]
        if val is None:
            val=""
        else:
            val=str(val)
        self._grid.SetCellValue(irow, icol, val)


    #--------------------------------------------------------
    # Move a block of rows within the data source
    # All cols numbers are logical
    # Oldrow is the 1st cols of the block to be moved
    # Newrow is the target position to which oldrow is moved
    def MoveRows(self, oldrow: int, numrows: int, newrow: int):       
        rows=self._datasource.Rows

        dest=newrow
        start=oldrow
        end=oldrow+numrows-1
        if newrow < oldrow:
            # Move earlier
            b1=rows[0:dest]
            i1=list(range(0, dest))
            b2=rows[dest:start]
            i2=list(range(dest, start))
            b3=rows[start:end+1]
            i3=list(range(start, end+1))
            b4=rows[end+1:]
            i4=list(range(end+1, len(rows)))
        else:
            # Move later
            b1=rows[0:start]
            i1=list(range(0, start))
            b2=rows[start:end+1]
            i2=list(range(start, end+1))
            b3=rows[end+1:end+1+dest-start]
            i3=list(range(end+1, end+1+dest-start))
            b4=rows[end+1+dest-start:]
            i4=list(range(end+1+dest-start, len(rows)))

        rows=b1+b3+b2+b4
        self._datasource.Rows=rows

        tpermuter=i1+i3+i2+i4
        permuter=[-1]*len(tpermuter)     # This next bit of code inverts the permuter into its anti-permuter. (There ought to be a more elegant way to generate it!)
        for i, r in enumerate(tpermuter):
            permuter[r]=i

        # Log("\npermuter: "+str(permuter))
        # Log("old editable rows: "+str(sorted(list(set([x[0] for x in self._datasource.AllowCellEdits])))))
        # Now use the permuter to update the cols numbers of the cells which are allowed to be edited
        for i, (row, col) in enumerate(self._datasource.AllowCellEdits):
            try:
                self._datasource.AllowCellEdits[i]=(permuter[row], col)
            except IndexError:
                pass
        # Log("new editable rows: "+str(sorted(list(set([x[0] for x in self._datasource.AllowCellEdits])))))


    #--------------------------------------------------------
    # Move a block of columns within the data source
    # All column numbers are logical
    # Oldcol is the 1st cols of the block to be moved
    # Numcols is the number of columns to be moved
    # Newcol is the target position to which oldrow is moved
    def MoveCols(self, oldcol: int, numcols: int, newcol: int):       
        self.Datasource.ColDefs.List=ListBlockMove(self.Datasource.ColDefs.List, oldcol, numcols, newcol)
        self.Datasource.AllowCellEdits=ListBlockMove(self.Datasource.AllowCellEdits, oldcol, numcols, newcol)
        for row in self._datasource.Rows:
            row.Cells=ListBlockMove(row.Cells, oldcol, numcols, newcol)


    # ------------------
    def CopyCells(self, top: int, left: int, bottom: int, right: int) -> None:       
        self.clipboard=[]
        for iRow in range(top, bottom+1):
            v=[]
            for jCol in range(left, right+1):
                v.append(self._datasource[iRow][jCol])
            self.clipboard.append(v)


    # ------------------
    def PasteCells(self, top: int, left: int) -> None:       
        # We paste the clipboard data into the block of the same size with the upper-left at the mouse's position
        # Might some of the new material be outside the current bounds?  If so, add some blank rows and/or columns

        # Define the bounds of the paste-to box
        pasteTop=top
        pasteBottom=top+len(self.clipboard)-1
        pasteLeft=left
        pasteRight=left+len(self.clipboard[0])-1

        # Does the paste-to box extend beyond the end of the available rows?  If so, extend the available rows.
        num=pasteBottom-len(self._datasource.Rows)+1
        if num > 0:
            self.Datasource.InsertEmptyRows(self.Datasource.NumRows, num)
        # # Refresh the datagrid from the Datasource to make it also bigger
        # self.RefreshWxGridFromDatasource(StartRow=pasteTop, EndRow=pasteBottom, StartCol=pasteLeft, EndCol=pasteRight)

        # Copy the cells from the clipboard to the grid in lstData.
        for i, row in enumerate(self.clipboard, start=pasteTop):
            for j, cellval in enumerate(row, start=pasteLeft):
                self._datasource[i][j]=cellval
        self.RefreshWxGridFromDatasource(StartRow=pasteTop, EndRow=pasteBottom, StartCol=pasteLeft, EndCol=pasteRight)


    def ExpandGridToInclude(self, irow: int, icol: int=0) -> None:
        if self._grid.NumberRows < irow:
            self._grid.AppendRows(irow+1-self._grid.NumberRows)

    # --------------------------------------------------------
    # Expand the grid's data source so that the local item (irow, icol) exists.
    def ExpandDataSourceToInclude(self, irow: int, icol: int=0) -> None:       
        assert irow >= 0 and icol >= 0

        # Add new rows if needed
        while irow >= self._datasource.NumRows:
            self._datasource.InsertEmptyRows(self._datasource.NumRows, irow-self._datasource.NumRows+1)

        # And add new columns
        # Many data sources do not allow expanding the number of columns, so check that first
        assert icol < len(self._datasource.ColDefs) or self._datasource.CanAddColumns
        if self._datasource.CanAddColumns:
            while icol >= len(self._datasource.ColDefs):
                self._datasource.ColDefs.append(ColDefinition())
                for j in range(self._datasource.NumRows):
                    self._datasource.Rows[j].append("") # Note that append is implemented only when columns can be added


    #------------------
    def OnGridCellChanged(self, event):       

        row=event.GetRow()
        col=event.GetCol()
        newVal=self._grid.GetCellValue(row, col)

        self.GridCellChangeProcessing(row, col, newVal)

    def GridCellChangeProcessing(self, row: int, col: int, newVal: str):

        # If we're entering data in a new cols or a new column, append the necessary number of new rows and/or columns to the data source
        self.ExpandDataSourceToInclude(row, col)

        self._datasource[row][col]=newVal
        # Log("set datasource("+str(cols)+", "+str(col)+")="+newVal)
        self.ColorSingleCellByValue(row, col)
        self.RefreshWxGridFromDatasource(StartRow=row, EndRow=row, StartCol=col, EndCol=col)
        self.AutoSizeColumns()

    # ------------------
    def OnGridEditorShown(self, event):       
        irow=event.GetRow()
        icol=event.GetCol()
        if self.Datasource.ColDefs[icol].IsEditable == IsEditable.No:
            event.Veto()
            return
        if self.Datasource.ColDefs[icol].IsEditable == IsEditable.Maybe:
            if (irow, icol) not in self.Datasource.AllowCellEdits:
                event.Veto()
                return

        # The cell is about to be edited: scroll it into view, and make sure its START is on screen -- for a cell
        # wider than the window (a merged text row), MakeCellVisible may leave its left part scrolled off. The
        # editor is clipped to the visible grid (ClippedTextEditor) and scrolls its own text from there.
        self._grid.MakeCellVisible(irow, icol)
        self._ScrollCellStartIntoView(irow, icol)


    # ------------------
    # If the cell's left edge is scrolled off the left of the grid window, scroll the grid so it shows.
    def _ScrollCellStartIntoView(self, irow: int, icol: int) -> None:
        rect=self._grid.CellToRect(irow, icol)
        sx, _=self._grid.CalcScrolledPosition(rect.x, rect.y)
        if sx >= 0:
            return
        xunit, _=self._grid.GetScrollPixelsPerUnit()
        if xunit > 0:
            self._grid.Scroll(rect.x//xunit, -1)


    # ------------------
    def OnGridLabelLeftClick(self, event):
        self.SaveClickLocation(event)

        if self.clickedColumn >= 0:
            self._grid.ClearSelection()
            self._grid.SelectCol(self.clickedColumn)

        if self.clickedRow >= 0:
            self._grid.ClearSelection()
            self._grid.SelectRow(self.clickedRow)


    def DefaultPopupEnabler(self, event, popup) -> None:       
        self.SaveClickLocation(event, "right")

        # Set everything to disabled.
        for mi in popup.GetMenuItems():
            mi.Enable(False)

        # Everything remains disabled when we're outside the defined columns
        if self.clickedColumn > len(self._datasource.ColDefs)+1:
            return

        # We enable the Copy item if have a selection
        if self.HasSelection():
            mi=popup.FindItemById(popup.FindItem("Copy"))
            mi.Enable(True)

        # We enable the Paste popup menu item if there is something to paste
        mi=popup.FindItemById(popup.FindItem("Paste"))
        mi.Enabled=self.clipboard is not None and len(self.clipboard) > 0 and len(self.clipboard[0]) > 0  # Enable only if the clipboard contains actual content


    # ------------------
    def OnGridLabelRightClick(self, event, m_GridLabelPopup):       
        if m_GridLabelPopup is None:
            event.Skip()
        self.DefaultPopupEnabler(event, m_GridLabelPopup)


    #------------------
    # This records the column and cols and disables all the popup menu items
    # Then it enables copy and paste if appropriate.
    # Further handling is the responsibility of the application which called it
    def OnGridCellRightClick(self, event, m_GridPopup):       
        self.SaveClickLocation(event, "right")
        self.DefaultPopupEnabler(event, m_GridPopup)
        event.Skip()    # Continue with default processing


    #-------------------
    def OnGridCellDoubleClick(self, event):       
        self.SaveClickLocation(event, "double")
        event.Skip()    # Continue with default processing


    #-------------------
    def OnGridCellLeftClick(self, event):       
        self.SaveClickLocation(event, "left")
        event.Skip()    # Continue with default processing


    #------------------------------------
    # In many even handlers we need to save the click location
    def SaveClickLocation(self, event, clicktype: str=""):       
        self.clickedColumn=event.GetCol()
        self.clickedRow=event.GetRow()
        self.clickType=clicktype


    #-------------------
    # Locate the selection, real or implied
    # There are three cases, in descending order of preference:
    #   There is a selection block defined
    #   There is a SelectedCells defined
    #   There is a GridCursor location
    def LocateSelection(self) -> tuple[int, int, int, int]:       
        if len(self._grid.SelectionBlockTopLeft) > 0 and len(self._grid.SelectionBlockBottomRight) > 0:
            top, left=self._grid.SelectionBlockTopLeft[0]
            bottom, right=self._grid.SelectionBlockBottomRight[0]
        elif len(self._grid.SelectedCells) > 0:
            top, left=self._grid.SelectedCells[0]
            bottom, right=top, left
        else:
            left=right=self._grid.GridCursorCol
            top=bottom=self._grid.GridCursorRow
        return top, left, bottom, right


    #------------------------------------
    def HasSelection(self) -> bool:       
        if len(self._grid.SelectionBlockTopLeft) > 0 and len(self._grid.SelectionBlockBottomRight) > 0:
            return True
        if len(self._grid.SelectedCells) > 0:
            return True
        return False


    #------------------------------------
    def SelectRows(self, top, bottom) -> None:       
        self._grid.SelectRow(top)
        for i in range(top+1, bottom+1):
            self._grid.SelectRow(i, addToSelected = True)


    #------------------------------------
    def SelectCols(self, left, right) -> None:       
        self._grid.SelectCol(left)
        for i in range(left+1, right+1):
            self._grid.SelectCol(i, addToSelected = True)


    #------------------------------------
    # Return a box which bounds all selections in the grid
    # Top, Left, Bottom, Right
    def SelectionBoundingBox(self) -> tuple[int, int, int, int]|None:       
        if len(self._grid.SelectionBlockTopLeft) == 0:
            return -1, -1, -1, -1
        top=99999
        left=99999
        for t, l in self._grid.SelectionBlockTopLeft:
            top=min(top, t)
            left=min(left, l)
        bottom=-1
        right=-1
        for b, r in self._grid.SelectionBlockBottomRight:
            bottom=max(bottom, b)
            right=max(right, r)

        return top, left, bottom, right


    #------------------------------------
    # Take the existing selected cells and extend the selection to the full rows
    def ExtendRowSelection(self) -> tuple[int, int]:       
        if len(self._grid.SelectionBlockTopLeft) == 0:
            return -1, -1
        top, _, bottom, _=self.SelectionBoundingBox()
        self.SelectRows(top, bottom)
        return top, bottom


    #------------------------------------
    # Take the existing selected cells and extend the selection to the full columns
    def ExtendColSelection(self) -> tuple[int, int]:       
        if len(self._grid.SelectionBlockTopLeft) == 0:
            return -1, -1
        _, left, _, right=self.SelectionBoundingBox()
        self.SelectCols(left, right)
        return left, right

    #-------------------
    def OnKeyDown(self, event):       
        top, left, bottom, right=self.LocateSelection()

        if event.KeyCode == 67 and self.cntlDown:   # cntl-C
            self.CopyCells(top, left, bottom, right)

        elif event.KeyCode == 86 and self.cntlDown and self.clipboard is not None and len(self.clipboard) > 0: # cntl-V
            self.PasteCells(top, left)

        elif event.KeyCode == 65 and self.cntlDown:   # cntl-A: select all rows that have content
            if self.Datasource.NumRows > 0:
                self.SelectRows(0, self.Datasource.NumRows-1)

        elif event.KeyCode == 308:                  # cntl key alone
            self.cntlDown=True

        elif event.KeyCode == wx.WXK_F5:                   # Kludge to be able to force a refresh (press "d")
            self.RefreshWxGridFromDatasource()

        elif event.KeyCode == 314 and self.HasSelection():      # Left arrow
            #print("**move left")
            left, right=self.ExtendColSelection()
            if right != -1 and left > 0:   # There must be a selection and there must be at least one col open to the left
                if right < self.Datasource.NumCols:  # Entire block must be within defined cells
                    if self.Datasource.CanMoveColumns:
                        self.MoveCols(left, right-left+1, left-1)     # And move 'em left 1
                        self.SelectCols(left-1, right-1)
                        self.RefreshWxGridFromDatasource(StartCol=left-1, EndCol=right)

        elif event.KeyCode == 315 and self.HasSelection():      # Up arrow
            top, bottom=self.ExtendRowSelection()
            if top != -1 and top > 0:   # There must be a selection there must be at least one col open to the top
                if bottom < self.Datasource.NumRows:  # Entire block must be within defined cells
                    self.MoveRows(top, bottom-top+1, top-1)     # And move 'em up 1
                    self.SelectRows(top-1, bottom-1)
                    self.RefreshWxGridFromDatasource(StartRow=top-1, EndRow=bottom)
                    # Near the top edge, keep one non-selected row visible above the moving block so a
                    # group header scrolls into view before the block reaches it. (No-op mid-list.)
                    if top-2 >= 0:
                        self._grid.MakeCellVisible(top-2, 0)

        elif event.KeyCode == 316 and self.HasSelection():      # Right arrow
            #print("**move right")
            left, right=self.ExtendColSelection()
            if right != -1 and right < self.Datasource.NumCols-1:   # There must be a selection and at least one available col to the right
                if self.Datasource.CanMoveColumns:
                    self.MoveCols(left, right-left+1, left+1)     # And move 'em up 1
                    self.SelectCols(left+1, right+1)
                    self.RefreshWxGridFromDatasource(StartCol=left, EndCol=right+1)

        elif event.KeyCode == 317 and self.HasSelection():      # Down arrow
            top, bottom=self.ExtendRowSelection()
            if top != -1 and bottom < self.Datasource.NumRows-1:   # There must be a selection and at least one cols available beloe the selection's bottom
                if bottom < self.NumRows-1:  # Entire block must be within defined cells
                    self.MoveRows(top, bottom-top+1, top+1)     # And move 'em down 1
                    self.SelectRows(top+1, bottom+1)
                    self.RefreshWxGridFromDatasource(StartRow=top, EndRow=bottom+1)
                    # Near the bottom edge, keep the bottom of the moving block visible (no margin row
                    # below it, unlike the top). (No-op mid-list.)
                    self._grid.MakeCellVisible(bottom+1, 0)

        else:
            event.Skip()

    #-------------------
    def OnKeyUp(self, event):       
        if event.KeyCode == 308:                    # cntl
            self.cntlDown=False


    #------------------
    # Copy the selected cells into the clipboard object.
    def OnPopupCopy(self, event):       
        self._grid.SaveEditControlValue()
        # (We can't simply store the coordinates because the user might edit the cells before pasting.)
        top, left, bottom, right=self.LocateSelection()
        self.CopyCells(top, left, bottom, right)
        # self.RefreshWxGridFromDatasource()


    #------------------
    # Paste the cells on the clipboard into the grid at the click location
    def OnPopupPaste(self, event):       
        self._grid.SaveEditControlValue()
        top, left, _, _=self.LocateSelection()
        self.PasteCells(top, left)


    #------------------------------------
    def OnPopupEraseSelection(self, event):       
        self._grid.SaveEditControlValue()
        top, left, bottom, right=self.Datasource.LimitBoxToActuals(self.LocateSelection())
        for irow in range(top, bottom+1):
            for icol in range (left, right+1):
                self.Datasource[irow][icol]=""
        self.RefreshWxGridFromDatasource(StartRow=top, EndRow=bottom, StartCol=left, EndCol=right)       # (Inclusive)


    #------------------------------------
    # Delete the selected columns
    def DeleteSelectedColumns(self):       
        self._grid.SaveEditControlValue()
        _, left, _, right=self.SelectionBoundingBox()
        if left == -1 or right == -1:
            del self.Datasource.ColDefs[self.clickedColumn]
            for i, row in enumerate(self.Datasource.Rows):
                row.DelCol(self.clickedColumn)
        else:
            icols=slice(left, right+1)
            del self.Datasource.ColDefs[icols]
            for i, row in enumerate(self.Datasource.Rows):
                row.DelCol(icols)
        self._grid.ClearSelection()
        self.RefreshWxGridFromDatasource()


    #------------------------------------
    def DeleteSelectedRows(self):       
        self._grid.SaveEditControlValue()
        top, _, bottom, _=self.SelectionBoundingBox()
        if top == -1 or bottom == -1:
            top=self.clickedRow
            bottom=self.clickedRow
        del self.Datasource.Rows[top:bottom+1]
        self._grid.ClearSelection()
        self.RefreshWxGridFromDatasource()


    #------------------------------------
    def OnPopupRenameCol(self, event):       
        self._grid.SaveEditControlValue()
        v=MessageBoxInput("Enter the new column name", title="Renaming column", ignoredebugger=True)
        if v is not None:
            icol=self.clickedColumn
            self.Datasource.ColDefs[icol].Name=v
            self.RefreshWxGridFromDatasource()


    #------------------------------------
    def InsertColumnMaybeQuery(self, icol: int, name: str= "") -> None:       
        self._grid.SaveEditControlValue()
        if name == "":
            name=MessageBoxInput("Enter the new column's name", title="Inserting column", ignoredebugger=True)
            if name is None or len(name.strip()) == 0:
                #event.Skip()
                return

        for row in self.Datasource.Rows:
            row._cells=row._cells[:icol+1]+[""]+row._cells[icol+1:]
        self.Datasource.ColDefs=self.Datasource.ColDefs[:icol+1]+ColDefinitionsList([ColDefinition(name)])+self.Datasource.ColDefs[icol+1:]
        self.RefreshWxGridFromDatasource()


    #------------------------------------
    def DeleteColumn(self, icol: int) -> None:       
        self._grid.SaveEditControlValue()

        for row in self.Datasource.Rows:
            if icol == 0:
                row._cells=row._cells[1:]
            elif icol == self.NumCols-1:
                row._cells=row._cells[:-1]
            else:
                row._cells=row._cells[:icol]+row._cells[icol+1:]

        # And now the column header
        if icol == 0:
            self.Datasource.ColDefs=self.Datasource.ColDefs[1:]
        elif icol == len(self.Datasource.ColDefs)-1:
            self.Datasource.ColDefs=self.Datasource.ColDefs[:-1]
        else:   # It's in the middle
            self.Datasource.ColDefs=self.Datasource.ColDefs[:icol]+self.Datasource.ColDefs[icol+1:]

        self.RefreshWxGridFromDatasource()


    #------------------------------------
    def OnPopupInsertColLeft(self, event):       
        self._grid.SaveEditControlValue()
        self.InsertColumnMaybeQuery(self.clickedColumn-1)


    #------------------------------------
    def OnPopupInsertColRight(self, event):       
        self._grid.SaveEditControlValue()
        self.InsertColumnMaybeQuery(self.clickedColumn)


    # ------------------
    def HideRowLabels(self) -> None:       
        self._grid.HideRowLabels()
    def ShowRowLabels(self) -> None:
        self._grid.SetRowLabelSize(80)

    # ------------------
    def HideColLabels(self) -> None: 
        self._grid.HideColLabels()
